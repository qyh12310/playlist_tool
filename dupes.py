# -*- coding: utf-8 -*-
"""重复曲目检测，以及 `_dupes_review` 复核区的搬移 / 统计 / 一键恢复。"""
import json
import os
import re
import shutil
import time

from config import AUDIO_EXTS
from core import CACHE_LOCK, _sort_files, is_junk_file, load_cache, locked_cache, save_cache
from tags import read_tags

# ================= 重复曲目检测 =================
DUP_BR = re.compile(r'[\(\（\[\【]([^\)）\]\】]*)[\)）\]\】]')
_ROMAN = re.compile(r'(?<![a-z])(x{0,3})(ix|iv|v?i{0,3})(?![a-z])')
_GSYM = re.compile(r'[△▽○●◎☆★♪♬♩※]')
_GKEY = re.compile(r'\b([a-g])\s?(major|minor|moll|dur)\b')
_CNUM = re.compile(r'第([一二三四五六七八九十]+)')

# 版本类别：命中即视为「同一首的不同版本」，不参与合并
# 拉丁词由 _kw_hit 按词边界比对，空格会展开成 [\s._-]*，所以 'inst' 一条即可覆盖
# inst. / inst mix / inst-；不要为每种写法各加一条
DUP_VER_RULES = [
    ('remaster', ('remaster', 'remastered', 'remastering', 'リマスター', '重制', '重製')),
    ('offvocal', ('off vocal', 'off-vocal', 'offvocal', 'no lead', 'no-lead', 'ナシ',
                  'なし', 'アカペラ', 'acapella', 'a cappella', 'acappella',
                  'カラオケ', 'karaoke', '伴奏', 'オフボーカル', 'オフヴォーカル')),
    ('instrumental', ('instrumental', 'inst', 'インスト')),
    ('size', ('size', 'サイズ')),
    ('chorus', ('合唱', '独唱', 'ソロ', 'solo', 'デュエット', 'duet', 'chorus', 'コーラス',
                '全員', 'ユニット', 'all star')),
    ('other', ('ver', 'version', 'mix', 'remix', 'arrange', 'アレンジ', 'edit', 'cover',
               'カバー', 'live', 'acoustic', 'demo', '8bit', 'piano', '弾き語り', 'reprise',
               'リミックス', 'take', 'リテイク')),
]
DUP_SRC_KW = ('from ', '原曲', 'tvアニメ', 'アニメ', '主題歌', '主题歌', 'より', 'ost',
              'サントラ', 'original cover', '収録', 'オープニング', 'エンディング', 'ed ', 'op ')

DUP_OPTS_DEFAULT = {
    'diff_artist': False,        # 同名同长但歌手不同 → 列进「疑似」
    'same_artist_diff_dur': True,  # 同歌手同名但时长不同 → 列进「版本」
    'remaster': True,
    'offvocal': True,
    'instrumental': True,
    'size': True,
    'chorus': True,
    'other': True,
    'merge_alias': True,         # 括号=译名 → 视为同一首
    'drop_source': True,         # 括号=来源说明 → 当噪音
    'merge_case': True,          # 大小写/标点/全半角差异 → 视为同名
    'merge_artist': True,        # 歌手标签多值/译名 → 视为同一歌手
}


def _dnorm(s):
    import unicodedata
    s = unicodedata.normalize('NFKC', s or '').casefold()
    return re.sub(r'\s+', ' ', s).strip()


ART_STOP = {'cv', 'feat', 'ft', 'from', 'the', 'and', 'with', 'various', 'artists',
            'unknown', 'va', 'star', 'stars'}

# feat./ft./featuring：合作演唱标记。同一首「A」与「A feat. B」是两次不同的演唱，
# 不能当重复删掉，也不是同一首歌的母带差异——按「版本」处理。
FEAT_RE = re.compile(r'(?i)(?<![a-z])(?:feat|ft|featuring)(?![a-z])\.?\s*')
SIG_LABEL = {'feat': 'feat.'}


def _feat_key(artist):
    """歌手串里 feat. 之后的客座者指纹；没有 feat. 返回 None。
    客座者不同（A feat.B / A feat.C）也算不同版本，所以把客座者的名字纳入指纹。"""
    s = _dnorm(artist or '')
    m = FEAT_RE.search(s)
    if not m:
        return None
    rest = s[m.end():]
    toks = ' '.join(sorted(_art_tokens(rest)))
    if toks:
        return toks
    # 单字客座者（A feat. B）会被「歌名词至少 2 字符」那条规则滤掉，这里退回整体归一
    return re.sub(r'[^0-9a-z\u3040-\u30ff\u4e00-\u9fff]+', '', rest) or '-'


def _art_tokens(s):
    """歌手串 -> 名字集合。多值分隔符不统一（, ; / 、 & ×），括号里常有译名/声优"""
    t = _dnorm(s)
    t = DUP_BR.sub(lambda m: '\x00' + m.group(1) + '\x00', t)   # 括号内容也算名字（译名/声优）
    t = re.sub(r'(?<![a-z])(cv|from|feat|ft|with|the)(?![a-z])\.?\s*[:：]?', ' ', t)
    toks = set()
    for unit in re.split(r'[;,\u3001&\u00d7|\x00]+', t):          # 顿号、&、×、括号
        unit = unit.replace('\u30fb', '').replace('\uff65', '')   # 中点属于日文名字，不算分隔
        unit = re.sub(r'[^0-9a-z\u3040-\u30ff\u4e00-\u9fff ]+', ' ', unit).strip()
        if not unit:
            continue
        whole = unit.replace(' ', '')
        if len(whole) >= 2:            # 单字符 token 多是 "CV:" / "feat." 拆出来的残渣
            toks.add(whole)
        for w in unit.split():
            # 代价：单字母艺人（M / K）认不出来。宁可漏判也不要把残渣当歌手，
            # 因为假阳性会让「不同歌手」的判定失效，波及整组
            if len(w) >= 2 and w not in ART_STOP:
                toks.add(w)
    return frozenset(toks)


_KW_CACHE = {}


def _kw_hit(kw, text):
    """拉丁词按词边界比对（believe 不该命中 live，forever 不该命中 ver）；中日文才用子串"""
    if not re.search(r'[a-z]', kw):
        return kw in text
    r = _KW_CACHE.get(kw)
    if r is None:
        body = re.escape(kw).replace(r'\ ', r'[\s._\-]*')
        r = re.compile(r'(?<![a-z0-9])' + body + r'(?![a-z])')
        _KW_CACHE[kw] = r
    return bool(r.search(text))


def _br_class(b, base):
    nb = _dnorm(b)
    for cls, kws in DUP_VER_RULES:
        for kw in kws:
            if _kw_hit(kw, nb):
                return cls, kw.replace(' ', '')
    if any(k in nb for k in DUP_SRC_KW):
        return 'source', ''
    hanz = re.search(r'[\u4e00-\u9fff]', b)
    kana = re.search(r'[\u3040-\u30ff]', b)
    latin = re.search(r'[A-Za-z]', b)
    has_digit = re.search(r'\d', b)
    base_kana = re.search(r'[\u3040-\u30ff]', base)
    base_hanz = re.search(r'[\u4e00-\u9fff]', base)
    base_latin = re.search(r'[A-Za-z]', base)
    if not has_digit:
        if hanz and not latin and not kana:                     # (千本樱)
            if base_kana or base_hanz:
                return 'alias', ''
        # 20 是经验值：短拉丁括号多半是译名或英文副题（(Initial)、(reunion)）；
        # 更长的通常是一整句说明 / feat. 合作方，当区分符比当译名安全
        if latin and not hanz and not kana and len(b) <= 20:    # (Initial)
            if base_kana or base_hanz:
                return 'alias', ''
    return 'content', ''


# 26 是经验上限：破折号里夹的版本词（-Instrumental-）通常很短，
# 放开长度会把「曲名 - 一整句副标题 - 曲名」也当成版本
DUP_DASH = re.compile(r'[-–—~～]\s*([^-–—~～]{1,26}?)\s*[-–—~～]')


def _dup_parts(title, opts):
    t = _dnorm(title)
    sig, disc, content = set(), set(), []
    for m in DUP_BR.finditer(t):
        inner = m.group(1)
        cls, kw = _br_class(inner, DUP_BR.sub(' ', t))
        if cls in ('remaster', 'offvocal', 'instrumental', 'size', 'chorus', 'other'):
            if opts.get(cls, True):
                sig.add((cls, kw))
            else:
                content.append(_dnorm(inner))
        elif cls == 'source':
            if not opts.get('drop_source', True):
                content.append(_dnorm(inner))
        elif cls == 'alias':
            # 译名括号（千本桜(千本樱)）默认合并：不进 content 就不参与区分，
            # 主体里的假名/汉字已经能对上，不需要额外动作
            if not opts.get('merge_alias', True):
                content.append(_dnorm(inner))
        else:
            content.append(_dnorm(inner))
    body = t
    for m in DUP_DASH.finditer(t):
        cls, kw = _br_class(m.group(1), DUP_BR.sub(' ', t))
        if cls in ('remaster', 'offvocal', 'instrumental', 'size', 'chorus', 'other'):
            if opts.get(cls, True):
                sig.add((cls, kw))
                body = body.replace(m.group(0), ' ')
            else:
                content.append(_dnorm(m.group(1)))
    base = DUP_BR.sub(' ', body)
    def key(x):
        x = re.sub(r'[\-–—_\.,!?\'"`~:;；、·/\\|。，．・（）「」『』〈〉《》【】〔〕…‥]+', '', x)
        return re.sub(r'\s+', '', x)
    bk = key(base)
    d = set()
    for x in re.findall(r'\d+', t):
        d.add('n:' + x)
    for m in _ROMAN.finditer(t):
        if m.group(0):
            d.add('r:' + m.group(0))
    d |= {'c:' + x for x in _CNUM.findall(t)}
    for a, b in _GKEY.findall(t):
        d.add('k:' + a + b)
    d |= {'s:' + x for x in _GSYM.findall(t)}
    for c in content:
        if c:
            d.add('b:' + key(c))
    if not opts.get('merge_case', True):
        d.add('x:' + t)
    return {'base': bk, 'sig': frozenset(sig), 'disc': frozenset(d)}


def _split_artist(arr):
    """按歌手把同一个标题桶拆开：翻唱/异曲同名不应互相牵连"""
    known = [r for r in arr if r['atoks']]
    unknown = [r for r in arr if not r['atoks']]
    if not known:
        return [arr]
    out = []
    for r in known:
        placed = False
        for g in out:
            if g[0]['atoks'] & r['atoks']:
                g.append(r); placed = True; break
        if not placed:
            out.append([r])
    if unknown:
        out[-1].extend(unknown)
    return out


def _fmt_delta(sec):
    """时长差显示：7s / 1:12 / 3:09"""
    sec = int(sec or 0)
    if sec < 60:
        return '%ds' % sec
    return '%d:%02d' % (sec // 60, sec % 60)


def _cluster_dur(arr, tol=2.0):
    """按时长聚。取 max(2s, 2%)：短曲靠绝对容差，长曲靠相对容差——
    8 分钟的曲子若只给 2s，母带差异稍大就会把同一首拆成两组"""
    out = []
    for r in sorted(arr, key=lambda x: x['dur'] or 0):
        placed = False
        for g in out:
            ref = g[0]['dur'] or 0
            if ref and r['dur'] and abs(r['dur'] - ref) <= max(tol, ref * 0.02):
                g.append(r); placed = True; break
        if not placed:
            out.append([r])
    return out


def find_duplicates(root, opts=None):
    o = dict(DUP_OPTS_DEFAULT)
    o.update({k: bool(v) for k, v in (opts or {}).items() if k in DUP_OPTS_DEFAULT})
    c = load_cache(root)
    if not c:
        return {'error': '还没有索引，先扫描一次'}
    recs, skipped = [], 0
    for f in c['files']:
        if f['size'] <= 0:
            skipped += 1
            continue
        tag = f.get('tag') or {}
        t = (tag.get('title') or '').strip()
        from_name = False
        if not t:
            t = os.path.splitext(f['name'])[0]
            t = re.sub(r'^\s*\d{1,3}\s*[\.\-_、:：]\s*', '', t)
            from_name = True
        p = _dup_parts(t, o)
        if not p['base']:
            continue
        arts = (tag.get('artist') or '').strip()
        sig = set(p['sig'])
        fk = _feat_key(arts)
        if fk is not None:           # 合作演唱 → 版本标记（有无 feat. / 客座者是谁 都算差异）
            sig.add(('feat', fk))
        recs.append({
            'rel': f['rel'], 'name': f['name'], 'dir': f['dir'], 'ext': f['ext'],
            'size': f['size'], 'title': t, 'from_name': from_name,
            'artist': arts,
            'album': (tag.get('album') or '').strip(),
            'dur': tag.get('dur') or 0,
            'base': p['base'], 'sig': frozenset(sig), 'disc': p['disc'],
            'orig': 0 if p['sig'] else 1,
            'atoks': (_art_tokens(arts) if o['merge_artist']
                      else (frozenset([_dnorm(arts)]) if arts else frozenset())),
        })

    buckets = {}
    for r in recs:
        buckets.setdefault((r['base'], r['disc']), []).append(r)

    ext_rank = {'.dsf': 5, '.dff': 5, '.flac': 4, '.wav': 3, '.ape': 3, '.m4a': 2, '.mp3': 1}
    def better(a, b):
        if a.get('orig', 0) != b.get('orig', 0):
            return a if a.get('orig', 0) > b.get('orig', 0) else b
        ra, rb = ext_rank.get('.' + a['ext'].lower(), 0), ext_rank.get('.' + b['ext'].lower(), 0)
        if ra != rb:
            return a if ra > rb else b
        if (a['dur'] or 0) != (b['dur'] or 0):
            return a if (a['dur'] or 0) > (b['dur'] or 0) else b
        return a if a['size'] > b['size'] else b

    def item_of(r):
        return {k: r[k] for k in ('rel', 'name', 'dir', 'ext', 'size', 'title', 'artist',
                                  'album', 'dur', 'from_name', 'orig')}

    groups, seen = [], set()

    def emit(prefix, tier, why, arr):
        key = (prefix,) + tuple(sorted(r['rel'] for r in arr))
        if key in seen:
            return
        seen.add(key)
        groups.append({'tier': tier, 'reason': why, 'items': [item_of(r) for r in arr]})

    def tier_of(arr):
        toks = [r['atoks'] for r in arr if r['atoks']]
        if not toks:
            return 'confirm', '同名同长（无歌手标签）'
        common = set.intersection(*[set(t) for t in toks])
        if common:
            return 'confirm', '同名同长同歌手'
        if len(toks) < len(arr):
            return 'confirm', '同名同长（部分无歌手）'
        return ('suspect', '同名同长·歌手不同') if o['diff_artist'] else (None, '')

    for _, items in buckets.items():
        if len(items) < 2:
            continue
        bysig = {}
        for it in items:
            bysig.setdefault(it['sig'], []).append(it)
        reps, reasons = [], []
        for sig, arr in bysig.items():
            # 同一时长桶：先看是不是同一歌手
            for g in _cluster_dur(arr):
                if len(g) < 2:
                    continue
                parts = _split_artist(g)
                if len(parts) == 1:
                    emit('c', 'confirm', tier_of(g)[1] or '同名同长', g)
                    continue
                for part in parts:
                    if len(part) >= 2:
                        emit('c', 'confirm', '同名同长同歌手', part)
                if o['diff_artist']:
                    emit('s', 'suspect', '同名同长·歌手不同',
                         [max(part, key=lambda x: x['size']) for part in parts])
            # 同一歌手、同一版本但时长不同 → 版本
            if o['same_artist_diff_dur']:
                for acl in _split_artist(arr):
                    dg = _cluster_dur(acl)
                    if len(dg) > 1:
                        ds = [g[0]['dur'] for g in dg if g[0]['dur']]
                        delta = (max(ds) - min(ds)) if len(ds) > 1 else 0
                        why = '同名·时长差 ' + _fmt_delta(delta)
                        # 只差几秒的多半是同一录音的不同母带/裁剪，标一句让用户直接判断
                        if delta and delta <= max(8, min(ds) * 0.05):
                            why += '·疑似同一录音'
                        emit('v', 'version', why,
                             [max(g, key=lambda x: x['size']) for g in dg])
            reps.append(max(arr, key=lambda x: x['size']))
            for cls, kw in sig:
                if kw:
                    reasons.append(SIG_LABEL.get(cls, kw))
        if len(bysig) > 1:
            emit('m', 'version', '版本：' + (' / '.join(sorted(set(reasons))) or '多版本'), reps)

    order = {'confirm': 0, 'version': 1, 'suspect': 2}
    groups.sort(key=lambda g: (order.get(g['tier'], 3), -len(g['items']), -sum(i['size'] for i in g['items'])))
    for g in groups:
        keep = g['items'][0]
        for it in g['items']:
            keep = better(keep, it)
        g['keep'] = keep['rel']
        origs = [i for i in g['items'] if i.get('orig')]
        g['title'] = (origs[0] if origs else g['items'][0])['title']
        g['saved'] = sum(i['size'] for i in g['items']) - keep['size']
    stat = {
        'files': len(recs), 'groups': len(groups),
        'confirm': sum(1 for g in groups if g['tier'] == 'confirm'),
        'version': sum(1 for g in groups if g['tier'] == 'version'),
        'suspect': sum(1 for g in groups if g['tier'] == 'suspect'),
        'dup_files': sum(len(g['items']) - 1 for g in groups),
        'saved': sum(g['saved'] for g in groups),
        'skipped': skipped,
    }
    return {'groups': groups, 'stat': stat, 'opts': o}


REVIEW_DIR = '_dupes_review'


def _manifest_path(root):
    return os.path.join(os.path.abspath(root), REVIEW_DIR, '_manifest.json')


def _load_manifest(root):
    try:
        with open(_manifest_path(root), encoding='utf-8') as f:
            j = json.load(f)
        return j if isinstance(j, list) else []
    except Exception:
        return []


def _save_manifest(root, items):
    p = _manifest_path(root)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(items, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


def _review_files(root):
    """复核区里所有音频文件（相对卡根的路径，用 / 分隔）"""
    base = os.path.abspath(root)
    rd = os.path.join(base, REVIEW_DIR)
    out = []
    for dp, dn, fn in os.walk(rd):
        for f in fn:
            if f == '_manifest.json' or is_junk_file(f) \
                    or os.path.splitext(f)[1].lower() not in AUDIO_EXTS:
                continue
            full = os.path.join(dp, f)
            out.append(os.path.relpath(full, base).replace(os.sep, '/'))
    return out


def _safe_rel(s):
    """卡内相对路径才算合法：.. 能跳出卡根，带盘符的绝对路径也不收。
    移动/删除类接口动的是真实文件，必须和 cleanup.move_dirs 同一套校验。"""
    s = str(s or '').replace('\\', '/').strip('/')
    if not s or '..' in s.split('/') or ':' in s.split('/')[0]:
        return None
    return s


def move_dupes(root, rels, dest=REVIEW_DIR):
    base = os.path.abspath(root)
    # dest 必须是卡内相对路径、且就在复核区里：清单/恢复/彻底删除都按
    # _dupes_review 前缀认，搬到别处就找不回来了；非法 dest 直接报错，不静默回退
    dest = str(dest or REVIEW_DIR).replace('\\', '/').strip('/')
    if _safe_rel(dest) is None or not (dest == REVIEW_DIR
                                       or dest.startswith(REVIEW_DIR + '/')):
        return {'moved': [], 'errors': [{'rel': '', 'err': '目标目录必须是卡内的 _dupes_review'}],
                'dest': REVIEW_DIR}
    moved, errs = [], []
    with CACHE_LOCK:
        man = _load_manifest(root)
        c = load_cache(root)
        # 顺手把标签抄进清单：文件移走后索引里就没有它了，复核区界面得靠这份快照显示曲名
        tag_of = {f['rel']: f.get('tag') for f in (c['files'] if c else [])}
        for rel in rels or []:
            safe = _safe_rel(rel)
            if safe is None:
                errs.append({'rel': str(rel), 'err': '路径非法（只接受卡内相对路径）'})
                continue
            rel = safe
            src = os.path.join(base, rel.replace('/', os.sep))
            if not os.path.isfile(src):
                errs.append({'rel': rel, 'err': '文件不存在'})
                continue
            dst = os.path.join(base, dest, rel.replace('/', os.sep))
            stem, ext = os.path.splitext(dst)
            n = 1
            while os.path.exists(dst):
                dst = '%s(%d)%s' % (stem, n, ext)
                n += 1
            try:
                size = os.path.getsize(src)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src, dst)
                moved.append(rel)
                man.append({'rel': rel,
                            'dest': os.path.relpath(dst, base).replace(os.sep, '/'),
                            'size': size, 'ts': int(time.time()),
                            'tag': tag_of.get(rel) or None})
            except OSError as e:
                errs.append({'rel': rel, 'err': str(e)})
        if moved:
            _save_manifest(root, man)
            if c:
                gone = set(moved)
                c['files'] = [f for f in c['files'] if f['rel'] not in gone]
                save_cache(root, c['files'], bad=c.get('bad', 0))
    return {'moved': moved, 'errors': errs, 'dest': dest}


def _clean_review_dirs(base, rd):
    """只删空目录。Windows 偶发占用，重试 4 次；返回删不掉的目录（含原因）"""
    stuck = []
    for _ in range(4):
        stuck = []
        for dp, dn, fn in os.walk(rd, topdown=False):
            if dp == rd:
                continue
            try:
                os.rmdir(dp)
            except OSError as e:
                stuck.append((os.path.relpath(dp, base), e.strerror))
        if not stuck:
            break
        time.sleep(0.25)
    try:
        os.rmdir(rd)
    except OSError as e:
        if stuck:
            stuck.append((REVIEW_DIR, e.strerror))
    return stuck


def review_items(root):
    """复核区明细：dest / 原路径 / 大小 / 标签。
    文件移走时索引里已删除，所以标签优先用清单快照；老清单没存标签的现场补读一次并回写"""
    base = os.path.abspath(root)
    raw = _load_manifest(root)
    man = {m.get('dest'): m for m in raw if m.get('dest')}
    out, dirty = [], False
    for dest in _review_files(root):
        full = os.path.join(base, dest.replace('/', os.sep))
        try:
            size = os.path.getsize(full)
        except OSError:
            continue
        m = man.get(dest)
        known = bool((m or {}).get('rel'))
        rel = ((m or {}).get('rel')
               or (dest[len(REVIEW_DIR) + 1:] if dest.startswith(REVIEW_DIR + '/') else dest))
        tag = (m or {}).get('tag') or {}
        if not tag:
            try:
                tag = read_tags(full)
            except Exception:
                tag = {}
        if not m:
            # 没有清单项 = 手工拖进来的，不知道原路径。
            # 这里绝不能把推导出来的 rel 落盘，否则删除时就无法反查索引条目
            m = {'dest': dest, 'size': size, 'ts': int(time.time()), 'tag': tag or None}
            raw.append(m)
            man[dest] = m
            dirty = True
        elif tag and not m.get('tag'):
            m['tag'] = tag
            dirty = True
        out.append({'dest': dest, 'rel': rel, 'size': size, 'tag': tag or {},
                    'known': known})
    if dirty:
        _save_manifest(root, raw)
    return out


def review_stat(root):
    items = review_items(root)
    return {'count': len(items), 'size': sum(i['size'] for i in items),
            'dir': REVIEW_DIR, 'items': items}


@locked_cache
def purge_dupes(root, dests):
    """彻底删除复核区里的文件（不可恢复）：同时删索引条目、清单项与空目录"""
    base = os.path.abspath(root)
    rd = os.path.join(base, REVIEW_DIR)
    rd_norm = os.path.normcase(rd).rstrip(os.sep) + os.sep
    man = _load_manifest(root)
    by_dest = {m.get('dest'): m for m in man if m.get('dest')}
    c = load_cache(root)
    purged, errs, gone_rel, gone_dest = [], [], set(), set()
    total = 0
    for dest in dests or []:
        dest = str(dest).replace('\\', '/').strip('/')
        if not dest.startswith(REVIEW_DIR + '/'):
            errs.append({'dest': dest, 'err': '不在复核区'})
            continue
        full = os.path.normpath(os.path.join(base, dest.replace('/', os.sep)))
        if not os.path.normcase(full).startswith(rd_norm):      # 防 .. 跳出复核区
            errs.append({'dest': dest, 'err': '路径越界'})
            continue
        if os.path.splitext(full)[1].lower() not in AUDIO_EXTS:
            errs.append({'dest': dest, 'err': '不是音频文件'})
            continue
        if not os.path.isfile(full):
            errs.append({'dest': dest, 'err': '文件不存在'})
            continue
        try:
            sz = os.path.getsize(full)
            os.remove(full)
        except OSError as e:
            errs.append({'dest': dest, 'err': str(e)})
            continue
        purged.append(dest)
        total += sz
        gone_dest.add(dest)
        rel = (by_dest.get(dest) or {}).get('rel')
        if rel:
            gone_rel.add(rel)
        elif c:
            # 手工拖进复核区的没有清单，只能反查：同名 + 同大小 + 原位置已经空了
            # （原位置还有文件的同名条目是「保留」的那份，绝不能删）
            stem, ext = os.path.splitext(os.path.basename(full))
            nm = re.sub(r'\(\d+\)$', '', stem) + ext
            cands = [f['rel'] for f in c['files']
                     if os.path.basename(f['rel']) == nm and f.get('size') == sz
                     and not os.path.isfile(os.path.join(base, f['rel'].replace('/', os.sep)))]
            if len(cands) == 1:
                gone_rel.add(cands[0])
    if purged:
        left = [m for m in man if m.get('dest') not in gone_dest]
        if left:
            _save_manifest(root, left)
        else:
            try:
                os.remove(_manifest_path(root))
            except OSError:
                pass
        if c:
            keep = [f for f in c['files'] if f['rel'] not in gone_rel]
            if len(keep) != len(c['files']):
                save_cache(root, keep, bad=c.get('bad', 0))
        _clean_review_dirs(base, rd)
    return {'purged': purged, 'bytes': total, 'errors': errs,
            'left': len(_review_files(root))}


@locked_cache
def restore_dupes(root, dests=None):
    """把复核区里的文件按原路径搬回去；目标已存在则不覆盖，列为冲突"""
    base = os.path.abspath(root)
    rd_norm = os.path.normcase(os.path.join(base, REVIEW_DIR)).rstrip(os.sep) + os.sep
    man = _load_manifest(root)
    by_dest = {m.get('dest'): m for m in man if m.get('dest')}
    todo = [d for d in (dests or []) if d] or _review_files(root)
    restored, conflicts, missing = [], [], []
    done_dest = set()
    for dest in todo:
        dest = str(dest).replace('\\', '/').strip('/')
        src = os.path.normpath(os.path.join(base, dest.replace('/', os.sep)))
        # 与 purge 同一套边界：只认复核区内的路径，防 .. 借恢复之名搬卡外文件
        if not dest.startswith(REVIEW_DIR + '/') \
                or not os.path.normcase(src).startswith(rd_norm):
            conflicts.append({'dest': dest, 'rel': '', 'err': '不在复核区'})
            continue
        if not os.path.isfile(src):
            missing.append(dest)
            continue
        rel = (by_dest.get(dest) or {}).get('rel')
        if not rel:
            rel = dest[len(REVIEW_DIR) + 1:] if dest.startswith(REVIEW_DIR + '/') else dest
        if _safe_rel(rel) is None:
            conflicts.append({'dest': dest, 'rel': rel, 'err': '原路径记录非法，未恢复'})
            continue
        target = os.path.join(base, rel.replace('/', os.sep))
        if os.path.exists(target):
            conflicts.append({'dest': dest, 'rel': rel, 'err': '原位置已有文件，未覆盖'})
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(src, target)
            restored.append(rel)
            done_dest.add(dest)
        except OSError as e:
            conflicts.append({'dest': dest, 'rel': rel, 'err': str(e)})
    # 清理清单与空目录
    if restored:
        left = [m for m in man if m.get('dest') not in done_dest]
        if left:
            _save_manifest(root, left)
        else:
            try:
                os.remove(_manifest_path(root))
            except OSError:
                pass
        rd = os.path.join(base, REVIEW_DIR)
        stuck = _clean_review_dirs(base, rd)
        # 回填索引：重新读这些文件的标签，不整盘重扫
        c = load_cache(root)
        if c:
            have = {f['rel'] for f in c['files']}
            add = []
            for rel in restored:
                if rel in have:
                    continue
                full = os.path.join(base, rel.replace('/', os.sep))
                try:
                    tag = read_tags(full)
                except Exception:
                    tag = {}
                add.append({'rel': rel, 'name': os.path.basename(rel),
                            'dir': os.path.dirname(rel), 'size': os.path.getsize(full),
                            'ext': os.path.splitext(rel)[1][1:].lower(), 'tag': tag})
            c['files'] = c['files'] + add
            _sort_files(c['files'])
            save_cache(root, c['files'], bad=c.get('bad', 0))
    return {'restored': restored, 'conflicts': conflicts, 'missing': missing,
            'left': len(_review_files(root)), 'stuck': stuck if restored else []}
