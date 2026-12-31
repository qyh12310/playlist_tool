# -*- coding: utf-8 -*-
"""歌词：在卡上定位 .lrc + 在线搜索（酷狗 / 网易云）+ 保存 / 移动 / 改名。

卡上歌词的三种位置（界面按这个优先级认）：
  same —— 和音频同目录，文件名 = 歌名.lrc
  lrc  —— 同目录下名为 LRC 的文件夹（文件夹名不区分大小写，扩展名也不区分）
  root —— 卡根下的歌词汇总目录，山灵 M1s 是 .downpic（界面上「根歌词目录」可改）

在线接口来自山灵 M1s 固件的逆向（D:\\PROJECT\\m1s\\_analysis\\NOTES.md §10.1）：
  酷狗：搜索拿 hash → krc.php?cmd=100 直接返回 LRC 文本
  网易云：搜索拿 songid → /api/song/media?id= 取 lyric 字段
"""
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

from core import is_junk_file, load_cache, skip_dir

LYRIC_EXT = '.lrc'
_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'


# ---------------------------------------------------------------- 路径工具

def norm_rel(s):
    """统一成 '/' 分隔的相对路径；带 .. 或盘符的视为非法。"""
    rel = str(s or '').replace('\\', '/').strip().strip('/')
    parts = [p for p in rel.split('/') if p not in ('', '.')]
    if any(p == '..' for p in parts):
        raise ValueError('路径里不能有 ..')
    if parts and ':' in parts[0]:
        raise ValueError('只接受卡内的相对路径')
    return '/'.join(parts)


def under_root(root, rel):
    """把相对路径解析到 root 内；越界返回 None。空 rel 返回 root 本身。"""
    root_abs = os.path.abspath(root)
    p = os.path.abspath(os.path.join(root_abs, norm_rel(rel).replace('/', os.sep)))
    try:
        inside = os.path.commonpath([p, root_abs]) == root_abs
    except ValueError:
        inside = False
    return p if inside else None


def _check_lyric(rel):
    if not rel or not rel.lower().endswith(LYRIC_EXT):
        raise ValueError('歌词文件名必须以 .lrc 结尾')


# ---------------------------------------------------------------- 扫描 & 匹配

def list_lyrics(root):
    """列出卡上所有 .lrc（rel，'/' 分隔）。跳过系统/回收目录与 AppleDouble 垃圾。"""
    root = os.path.abspath(root)
    out = []
    for dp, dns, fns in os.walk(root):
        # dotted=False：根歌词目录 .downpic 是点开头，必须保留
        dns[:] = [x for x in dns if not skip_dir(x, os.path.basename(dp), dotted=False)]
        for fn in fns:
            if fn.lower().endswith(LYRIC_EXT) and not is_junk_file(fn):
                out.append(os.path.relpath(os.path.join(dp, fn), root).replace('\\', '/'))
    return out


def suggest_dir(lyric_rels):
    """从歌词分布猜「根歌词目录」：卡根下哪个一级目录里**直接**放着一堆 .lrc。
    山灵卡上 .downpic 有 600 来个，而 other 这种是散在各子目录里的、不算。"""
    cnt = {}
    for rel in lyric_rels:
        parts = rel.split('/')
        if len(parts) == 2:                 # 一级目录/xxx.lrc
            cnt[parts[0]] = cnt.get(parts[0], 0) + 1
    if not cnt:
        return ''
    top, n = max(cnt.items(), key=lambda kv: kv[1])
    return top if n >= 3 else ''


def match_audio(files, lyric_rels, lyric_dir=''):
    """给每首歌找它对应的歌词文件。

    规则（按优先级）：
      same: 同目录里的 <歌名>.lrc
      lrc : 同目录下 LRC 子文件夹里的 <歌名>.lrc
      root: 根歌词目录（扁平）里的 <歌名>.lrc
    比较全部不区分大小写（卡是 FAT，Windows 上文件名大小写不可靠）。
    返回 (matched, orphans)：matched = {audio_rel: {'k': kind, 'p': lyric_rel}}。
    """
    by_dir = {}
    for rel in lyric_rels:
        d, _, n = rel.rpartition('/')
        by_dir.setdefault(d.lower(), {})[n.lower()] = rel
    ld = ''
    if lyric_dir:
        try:
            ld = norm_rel(lyric_dir).lower()
        except ValueError:
            ld = ''
    root_map = by_dir.get(ld, {}) if ld else {}

    matched = {}
    for f in files:
        rel = f.get('rel') or ''
        d, _, fn = rel.rpartition('/')
        stem = fn.rsplit('.', 1)[0] if '.' in fn else fn
        key = (stem + LYRIC_EXT).lower()
        dl = d.lower()
        hit = None
        for kind, table in (('same', by_dir.get(dl, {})),
                            ('lrc', by_dir.get((dl + '/lrc') if dl else 'lrc', {})),
                            ('root', root_map)):
            if key in table:
                hit = (kind, table[key])
                break
        if hit:
            matched[rel] = {'k': hit[0], 'p': hit[1]}
    used = {v['p'] for v in matched.values()}
    orphans = [r for r in lyric_rels if r not in used]
    return matched, orphans


def scan(root, files, lyric_dir=''):
    """检测整卡歌词情况，返回前端要的全部数据。"""
    root_abs = os.path.abspath(root)
    lyrics = list_lyrics(root_abs)
    suggested = suggest_dir(lyrics)
    ldir = ''
    if lyric_dir:
        try:
            ldir = norm_rel(lyric_dir)
        except ValueError:
            ldir = ''
    if not ldir:
        ldir = suggested
    matched, orphans = match_audio(files, lyrics, ldir)

    def _sz(rel):
        try:
            return os.path.getsize(os.path.join(root_abs, rel.replace('/', os.sep)))
        except OSError:
            return 0

    # 根歌词目录里有多少个没对上的也得算进 orphan：已经全在 orphans 里了
    return {
        'ok': True,
        'lyric_dir': ldir,
        'suggested': suggested,
        'lyric_dir_exists': bool(ldir) and os.path.isdir(
            os.path.join(root_abs, ldir.replace('/', os.sep))),
        'lyric_count': len(lyrics),
        'audio_count': len(files),
        'matched': matched,
        'orphans': [{'p': r, 'size': _sz(r)} for r in orphans],
        'kinds': {
            'same': sum(1 for v in matched.values() if v['k'] == 'same'),
            'lrc': sum(1 for v in matched.values() if v['k'] == 'lrc'),
            'root': sum(1 for v in matched.values() if v['k'] == 'root'),
        },
    }


# ---------------------------------------------------------------- 闲置歌词 -> 缺词歌曲

# 纯音乐 / 伴奏类音频不参与匹配（歌词配上去没有意义）。
# 「piano ver.」这类通常也是无人的器乐版，一并避开。
_INSTR_RE = re.compile(
    r'(?i)(?:^|[\s\(\[（【_.\-])'
    r'(?:instrumental|inst\.?|off[\s_\-]*vocal|karaoke|backing[\s_\-]*track|'
    r'minus[\s_\-]*one|piano[\s_\-]*(?:ver\.?|version)|music[\s_\-]*box|'
    r'伴奏|纯音乐|纯音楽|インスト(?:ゥルメンタル)?|オフボーカル|カラオケ|無人声|无人声)'
    r'(?=$|[\s\)\]）】_.\-])'
)
_LY_BR = re.compile(r'[\(（\[【][^\)）\]】]*[\)）\]】]')
_LY_NUM = re.compile(r'^\s*\d{1,3}\s*[.\-_、)）]\s*')
_LY_DASH_LOOSE = re.compile(r'\s+[-–—－]\s*|\s*[-–—－]\s+')
_LY_DASH_TIGHT = re.compile(r'[-–—－]')


def _ly_key(s):
    """NFKC + 小写 + 只留字母数字和 CJK/假名，用于标题比对。"""
    x = unicodedata.normalize('NFKC', s or '').casefold()
    return re.sub(r'[^0-9a-z\u3040-\u30ff\u4e00-\u9fff]+', '', x)


def _ly_keys(s):
    """一个名字的多个 key：原样 + 去掉括号内容（版本/译名括号）。"""
    x = unicodedata.normalize('NFKC', s or '').casefold()
    out = {_ly_key(x), _ly_key(_LY_BR.sub(' ', x))}
    out.discard('')
    return out


def _ly_strip_num(s):
    return _LY_NUM.sub('', s or '').strip()


def _is_instrumental(f):
    t = f.get('tag') or {}
    return any(_INSTR_RE.search(x or '') for x in (t.get('title'), f.get('name')))


def _audio_title_keys(f):
    t = f.get('tag') or {}
    ks = set()
    if t.get('title'):
        ks |= _ly_keys(t['title'])
    stem = os.path.splitext(f.get('name') or '')[0]
    if stem:
        s = _ly_strip_num(stem)
        ks |= _ly_keys(s)
        parts = _LY_DASH_LOOSE.split(s)
        if len(parts) >= 2:
            ks |= _ly_keys(parts[1])
            ks |= _ly_keys(parts[-1])
    ks.discard('')
    return ks


def _audio_artist_keys(f):
    t = f.get('tag') or {}
    s = t.get('artist') or ''
    if not s:
        stem = _ly_strip_num(os.path.splitext(f.get('name') or '')[0])
        parts = _LY_DASH_LOOSE.split(stem)
        if len(parts) >= 2:
            s = parts[0]
    return _ly_keys(s)


def _orphan_key_scores(rel):
    """从闲置歌词文件名推出可能的歌名 key -> 基础分。
    - 整个文件名（去序号、去括号）最可信（3）
    - 横线分隔的两侧（`歌手 - 歌名` / `歌名-歌手`）次之（松 2 / 紧 1）
    - 空格分词后去掉末段（`歌名 歌手`）最低（1），实际命中时还要求歌手对得上
    """
    stem = _ly_strip_num(os.path.splitext(os.path.basename(rel))[0])
    out = {}

    def add(k, sc):
        if k and sc > out.get(k, 0):
            out[k] = sc

    for k in _ly_keys(stem):
        add(k, 3)
    for pat, sc in ((_LY_DASH_LOOSE, 2), (_LY_DASH_TIGHT, 1)):
        parts = pat.split(stem)
        if len(parts) >= 2:
            for x in parts:
                for k in _ly_keys(_ly_strip_num(x)):
                    add(k, sc)
    toks = stem.split()
    if len(toks) >= 2:
        for k in _ly_keys(' '.join(toks[:-1])):
            add(k, 1)
    return out, _ly_key(stem)


def _dest_for(audio_rel, where, ldir):
    d, _, fn = audio_rel.rpartition('/')
    stem = os.path.splitext(fn)[0]
    pre = (d + '/') if d else ''
    if where == 'lrc':
        return pre + 'LRC/' + stem + LYRIC_EXT
    if where == 'root':
        try:
            ld = norm_rel(ldir)
        except ValueError:
            ld = ''
        return (ld + '/' if ld else '') + stem + LYRIC_EXT
    return pre + stem + LYRIC_EXT


def plan_orphans(root, files, orphan_rels, matched, where='same', lyric_dir=''):
    """为选中的闲置歌词找「缺歌词、非伴奏」的歌曲，返回逐一计划。
    结果条目：
      status='match'    -> 带 audio / to / title / artist / dur / alts
      status='occupied' -> 有对得上的歌，但都已经有别的歌词（不抢）
      status='none'     -> 没找到对得上的歌
    同一个缺词歌曲只会分给第一条闲置歌词，后面的变 occupied/none。
    """
    root_abs = os.path.abspath(root)
    matched_set = set(matched or ())
    ldir = ''
    if lyric_dir:
        try:
            ldir = norm_rel(lyric_dir)
        except ValueError:
            ldir = ''
    if not ldir:
        try:
            ldir = suggest_dir(list_lyrics(root_abs)) or '.downpic'
        except OSError:
            ldir = '.downpic'

    idx_avail, idx_used = {}, {}
    for f in files:
        if _is_instrumental(f):
            continue
        ks = _audio_title_keys(f)
        if not ks:
            continue
        ent = (f, _audio_artist_keys(f))
        target = idx_used if f.get('rel') in matched_set else idx_avail
        for k in ks:
            target.setdefault(k, []).append(ent)

    def _variant_penalty(f):
        t = (f.get('tag') or {}).get('title') or ''
        s = t + ' ' + (f.get('name') or '')
        return 1 if re.search(r'(?i)(?:cover|live|remix|\bver\.?|\bversion|acoustic|demo)', s) else 0

    claimed = set()
    out = []
    for rel in orphan_rels:
        rel = str(rel or '').replace('\\', '/').strip('/')
        if not rel or not rel.lower().endswith(LYRIC_EXT):
            out.append({'from': rel, 'status': 'none'})
            continue
        cands, full = _orphan_key_scores(rel)
        best = {}
        for k, base in cands.items():
            for f, akeys in idx_avail.get(k, ()):
                arel = f['rel']
                if arel in claimed:
                    continue
                bonus = 5 if any(ak and ak in full for ak in akeys) else 0
                sc = base * 10 + bonus
                if not bonus and base < 3:
                    # 拆出来的弱 key 必须歌手对得上，避免 "Beautiful Birthday" 配到 "Beautiful"
                    continue
                if arel not in best or sc > best[arel][0]:
                    best[arel] = (sc, f)
        if best:
            ranked = sorted(best.values(), key=lambda x: (-x[0], _variant_penalty(x[1]), len(x[1]['rel']), x[1]['rel']))
            sc, f = ranked[0]
            claimed.add(f['rel'])
            t = f.get('tag') or {}
            to = _dest_for(f['rel'], where if where in ('same', 'root') else 'same', ldir)
            to_abs = under_root(root_abs, to)
            out.append({
                'from': rel, 'status': 'match', 'audio': f['rel'], 'to': to,
                'title': t.get('title') or os.path.splitext(f.get('name') or '')[0],
                'artist': t.get('artist') or '', 'dur': t.get('dur') or 0,
                'alts': len(ranked) - 1,
                'exists': bool(to_abs) and os.path.exists(to_abs),
            })
            continue
        occupied = any(cands[k] >= 2 for k in cands if k in idx_used)
        if not occupied:
            # 空格分隔的「歌名 歌手」弱 key 也看一下：歌手对上已配词歌也算 occupied
            for k, v in cands.items():
                if v >= 2 or k not in idx_used:
                    continue
                if any(any(ak and ak in full for ak in akeys) for _, akeys in idx_used[k]):
                    occupied = True
                    break
        out.append({'from': rel, 'status': 'occupied' if occupied else 'none'})
    return out


def hide_one(root, rel):
    """把闲置歌词改成 .lrc.bak，让它不再被当成歌词（不删文件）。"""
    try:
        s = norm_rel(rel)
        _check_lyric(s)
    except ValueError as e:
        return {'error': str(e)}
    sp = under_root(root, s)
    if not sp or not os.path.isfile(sp):
        return {'error': '歌词文件不存在'}
    base = s[:-len(LYRIC_EXT)]
    n, dst = 0, base + '.lrc.bak'
    while True:
        dp = under_root(root, dst)
        if not dp:
            return {'error': '路径越界'}
        if not os.path.exists(dp):
            break
        n += 1
        dst = base + '.lrc.bak%d' % n
    try:
        os.replace(sp, dp)
    except OSError as e:
        return {'error': '改名失败：%s' % e}
    return {'ok': True, 'from': s, 'to': dst}


def hide_many(root, rels):
    done, errs = [], []
    for rel in rels or []:
        r = hide_one(root, rel)
        if r.get('ok'):
            done.append(r)
        else:
            errs.append({'from': rel, 'error': r.get('error')})
    return {'ok': True, 'hidden': done, 'errors': errs}


# ---------------------------------------------------------------- 在线接口

def _http(url, data=None, headers=None, timeout=15):
    h = {'User-Agent': _UA, 'Accept': '*/*'}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    return urllib.request.urlopen(req, timeout=timeout).read()


def _txt(b):
    for enc in ('utf-8', 'gb18030'):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def kugou_search_url(kw, limit=8):
    return ('http://mobilecdn.kugou.com/api/v3/search/song?format=json&keyword=%s'
            '&page=1&pagesize=%d' % (urllib.parse.quote(kw), limit))


def kugou_lyric_url(h, dur_sec=0):
    return ('http://m.kugou.com/app/i/krc.php?cmd=100&hash=%s&timelength=%d'
            % (urllib.parse.quote(str(h)), int(dur_sec or 0) * 1000))


def search_kugou(kw, limit=8):
    j = json.loads(_txt(_http(kugou_search_url(kw, limit))))
    info = (j.get('data') or {}).get('info') or []
    out = []
    for it in info:
        h = it.get('hash') or ''
        if not h:
            continue
        # 热门歌曲的 128k hash 走 krc.php 经常返回空，同曲的 320/sq hash 却能取到；
        # 都带上，fetch 时依次试。
        hs = []
        for k in ('hash', '320hash', 'sqhash'):
            v = str(it.get(k) or '').strip()
            if v and v not in hs:
                hs.append(v)
        out.append({'src': 'kugou', 'id': str(h), 'hashes': hs,
                    'title': it.get('songname') or '',
                    'artist': it.get('singername') or '',
                    'album': it.get('album_name') or '',
                    'dur': int(it.get('duration') or 0)})
    return out


def search_163(kw, limit=8):
    body = urllib.parse.urlencode({'s': kw, 'offset': 0, 'limit': limit, 'type': 1}).encode()
    b = _http('http://music.163.com/api/search/pc', data=body,
              headers={'Content-Type': 'application/x-www-form-urlencoded',
                       'Cookie': 'NMTID='})
    j = json.loads(_txt(b))
    songs = (j.get('result') or {}).get('songs') or []
    out = []
    for s in songs:
        sid = s.get('id')
        if not sid:
            continue
        arts = '/'.join(a.get('name') or '' for a in (s.get('artists') or []) if a.get('name'))
        out.append({'src': '163', 'id': str(sid),
                    'title': s.get('name') or '', 'artist': arts,
                    'album': (s.get('album') or {}).get('name') or '',
                    'dur': int((s.get('duration') or 0) / 1000)})
    return out


def search(keyword, limit=8):
    """两个来源并发搜；任一挂掉不影响另一个，错误放进 errors。"""
    kw = (keyword or '').strip()
    if not kw:
        return {'error': '搜索词是空的'}
    out = [None, None]
    errs = {}

    def run(i, name, fn):
        try:
            out[i] = fn(kw, limit)
        except Exception as e:                       # noqa: BLE001 网络/解析都兜住
            errs[name] = '%s: %s' % (type(e).__name__, e)
            out[i] = []

    ts = [threading.Thread(target=run, args=(0, 'kugou', search_kugou)),
          threading.Thread(target=run, args=(1, '163', search_163))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    items = out[0] + out[1]
    return {'ok': True, 'items': items, 'errors': errs}


def fetch(src, ident, dur=0, alts=None):
    """取一首歌的歌词正文。酷狗返回的就是 LRC 文本（带 BOM/CRLF 原样保留）。
    alts 是酷狗同一首歌的其他 hash（320hash / sqhash），主 hash 没返回时依次兜底。"""
    ident = str(ident or '').strip()
    if not ident:
        return {'error': '缺少歌曲标识'}
    if src == 'kugou':
        for h in [ident] + [str(x).strip() for x in (alts or []) if str(x).strip()]:
            text = _txt(_http(kugou_lyric_url(h, dur)))
            body = text.lstrip('\ufeff \t\r\n')
            if body.startswith('['):
                return {'ok': True, 'src': 'kugou', 'text': text}
        return {'error': '酷狗没返回歌词：%s' % body[:60]}
    if src == '163':
        j = json.loads(_txt(_http('http://music.163.com/api/song/media?id=%s'
                                  % urllib.parse.quote(ident))))
        ly = j.get('lyric') or ''
        if not ly.strip():
            return {'error': '网易云这首没有歌词'}
        return {'ok': True, 'src': '163', 'text': ly}
    return {'error': '不认识的歌词来源：%s' % src}


# ---------------------------------------------------------------- 文件操作

def save(root, rel, text, overwrite=False):
    """写歌词到卡上（rel 是相对卡根的路径，必须以 .lrc 结尾）。"""
    try:
        rel = norm_rel(rel)
        _check_lyric(rel)
    except ValueError as e:
        return {'error': str(e)}
    p = under_root(root, rel)
    if not p:
        return {'error': '路径越界'}
    if os.path.exists(p):
        if os.path.isdir(p):
            return {'error': '目标是个目录'}
        if not overwrite:
            return {'error': '目标已存在', 'conflict': True, 'path': rel}
    d = os.path.dirname(p)
    try:
        if d:
            os.makedirs(d, exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text if isinstance(text, str) else str(text))
    except OSError as e:
        return {'error': '写入失败：%s' % e}
    return {'ok': True, 'path': rel, 'bytes': os.path.getsize(p)}


def move(root, src_rel, dst_rel, overwrite=False):
    """移动或重命名一个歌词文件。"""
    try:
        s = norm_rel(src_rel)
        t = norm_rel(dst_rel)
        _check_lyric(s)
        _check_lyric(t)
    except ValueError as e:
        return {'error': str(e)}
    if s == t:
        return {'error': '源和目标相同', 'same': True}
    sp, tp = under_root(root, s), under_root(root, t)
    if not sp or not tp:
        return {'error': '路径越界'}
    if not os.path.isfile(sp):
        return {'error': '源歌词文件不存在'}
    if os.path.exists(tp):
        if os.path.isdir(tp):
            return {'error': '目标是个目录'}
        if not overwrite:
            return {'error': '目标已存在', 'conflict': True, 'path': t}
    d = os.path.dirname(tp)
    try:
        if d:
            os.makedirs(d, exist_ok=True)
        os.replace(sp, tp)
    except OSError as e:
        return {'error': '移动失败：%s' % e}
    return {'ok': True, 'from': s, 'to': t}


def read(root, rel, limit=400000):
    try:
        r = norm_rel(rel)
    except ValueError as e:
        return {'error': str(e)}
    p = under_root(root, r)
    if not p or not os.path.isfile(p):
        return {'error': '文件不存在'}
    try:
        raw = open(p, 'rb').read(limit)
    except OSError as e:
        return {'error': str(e)}
    return {'ok': True, 'text': _txt(raw), 'size': os.path.getsize(p)}


# ---------------------------------------------------------------- 批量补齐缺词
# 把「缺歌词的歌」排成队列逐首搜双源，按 歌名/歌手/时长 挑最优候选，
# 分 ok（有把握）/ suspect（存疑）/ none（无结果）三档，预览后批量保存。
# 在线调用全部复用上面的 search/fetch，打桩测试时同样只换 _http 即可。

_BATCH_DUR_TOL = 15        # 时长差 ≤15s 算「对得上」（不同来源的时长有秒级舍入差）


def _batch_norm(s):
    """与前端单曲搜词同一口径：NFKC、小写、去括号内容、只留字母数字/CJK/假名。"""
    return _ly_key(_LY_BR.sub(' ', s or ''))


def _batch_score(it, want_t, want_a, dur):
    """候选打分（越小越好），与前端 lyDoSearch 的排序一致：
    歌名精确 > 包含 > 其它；歌手对上加分；翻唱/伴奏往后放；最后比时长差。"""
    t = _batch_norm(it.get('title'))
    a = _batch_norm(it.get('artist'))
    exact = bool(want_t) and t == want_t
    close = exact or bool(want_t and t and (want_t in t or t in want_t))
    artist_hit = bool(want_a and a and (want_a in a or a in want_a))
    dd = abs(int(it.get('dur') or 0) - dur) if (dur and it.get('dur')) else None
    ktv = bool(_INSTR_RE.search(it.get('title') or '')
               or re.search(r'(?i)翻自|翻唱|cover', it.get('title') or ''))
    sc = ((0 if exact else 1 if close else 2) * 100000
          + (0 if artist_hit else 1) * 20000
          + (5000 if ktv else 0)
          + (min(dd, 9999) if dd is not None else 9999))
    return sc, exact, close, artist_hit, dd, ktv


def _batch_one(f, where, ldir):
    """一首缺词歌的完整流程：搜索 → 打分 → 定档 → 取词。返回结果条目。"""
    t = f.get('tag') or {}
    title = t.get('title') or _ly_strip_num(os.path.splitext(f.get('name') or '')[0])
    artist = t.get('artist') or ''
    dur = int(t.get('dur') or 0)
    item = {'rel': f['rel'], 'title': title, 'artist': artist, 'dur': dur,
            'to': _dest_for(f['rel'], where, ldir),
            'status': 'none', 'why': '', 'cand': None, 'text': '', 'error': ''}
    kw = (title + ' ' + artist).strip()
    if not kw:
        item['why'] = '没有歌名也没有文件名，无法搜索'
        return item
    try:
        sr = search(kw)
    except Exception as e:                       # noqa: BLE001 网络/解析都兜住
        item['status'] = 'error'
        item['error'] = '%s: %s' % (type(e).__name__, e)
        return item
    cands = sr.get('items') or []
    if not cands:
        errs = sr.get('errors') or {}
        item['why'] = '没搜到结果' + ('（' + '；'.join('%s: %s' % kv for kv in errs.items()) + '）' if errs else '')
        return item
    want_t, want_a = _batch_norm(title), _batch_norm(artist)
    scored = []
    for i, it in enumerate(cands):
        sc, exact, close, artist_hit, dd, ktv = _batch_score(it, want_t, want_a, dur)
        scored.append((sc, i, it, exact, close, artist_hit, dd, ktv))
    scored.sort(key=lambda x: (x[0], x[1]))
    _sc, _i, best, exact, close, artist_hit, dd, ktv = scored[0]
    item['cand'] = {'src': best.get('src'), 'id': best.get('id'),
                    'title': best.get('title') or '', 'artist': best.get('artist') or '',
                    'dur': int(best.get('dur') or 0), 'hashes': best.get('hashes') or []}
    if not close:
        item['why'] = '没有同名候选（最接近：%s）' % (best.get('title') or '?')
        return item
    if exact and artist_hit and not ktv and (dd is None or dd <= _BATCH_DUR_TOL):
        item['status'] = 'ok'
        item['why'] = '歌名/歌手一致' + ('' if dd is None else '，时长差 %ds' % dd)
    else:
        reasons = []
        if not exact:
            reasons.append('歌名只是部分匹配')
        if not artist_hit:
            reasons.append('歌手不一致' if (want_a and _batch_norm(best.get('artist'))) else '歌手未知')
        if dd is not None and dd > _BATCH_DUR_TOL:
            reasons.append('时长差 %ds' % dd)
        if ktv:
            reasons.append('疑似翻唱/伴奏版')
        item['status'] = 'suspect'
        item['why'] = '；'.join(reasons) or '需人工确认'
    try:
        fr = fetch(best.get('src'), best.get('id'),
                   int(best.get('dur') or 0) or dur, best.get('hashes') or [])
    except Exception as e:                       # noqa: BLE001
        fr = {'error': '%s: %s' % (type(e).__name__, e)}
    if fr.get('ok'):
        item['text'] = fr.get('text') or ''
    else:
        item['status'] = 'error'
        item['error'] = fr.get('error') or '取词失败'
    return item


def batch_worker(job, where='same', lyric_dir='', delay=0.5, rels=None):
    """后台任务：逐首搜索 + 取词，限速 delay 秒/首，可取消（已完成部分保留）。
    结果放在 job['items']，正文也在里面；保存时以这份为准，客户端只传 rels。"""
    root = job['root']
    try:
        c = load_cache(root)
        if not c:
            job['phase'] = 'error'
            job['error'] = '还没有这个卡的索引，先在页① 扫描 / 载入'
            return
        ldir = ''
        if lyric_dir:
            try:
                ldir = norm_rel(lyric_dir)
            except ValueError:
                ldir = ''
        s = scan(root, c['files'], ldir)
        if not ldir:
            ldir = s['lyric_dir']
        matched = s['matched']
        by_rel = {f['rel']: f for f in c['files']}
        if rels:
            wanted, seen = [], set()
            for r in rels:
                r = str(r or '').replace('\\', '/').strip('/')
                if (r in by_rel and r not in matched and r not in seen
                        and not _is_instrumental(by_rel[r])):
                    wanted.append(r)
                    seen.add(r)
        else:
            wanted = [f['rel'] for f in c['files']
                      if f['rel'] not in matched and not f.get('empty')
                      and not _is_instrumental(f)]
        job['skipped_instr'] = sum(1 for f in c['files']
                                   if f['rel'] not in matched and _is_instrumental(f))
        job['total'] = len(wanted)
        job['phase'] = 'search'
        items = job['items'] = []
        for rel in wanted:
            if job['cancel']:
                break
            job['current'] = rel
            items.append(_batch_one(by_rel[rel], where, ldir))
            job['done'] += 1
            if job['cancel']:
                break
            if delay > 0:
                time.sleep(delay)
        job['phase'] = 'cancelled' if job['cancel'] else 'done'
    except Exception as e:
        import traceback
        traceback.print_exc()
        job['error'] = '%s: %s' % (type(e).__name__, e)
        job['phase'] = 'error'
    finally:
        job['t1'] = time.time()


def batch_apply(root, items, rels, where='same', lyric_dir='', overwrite=False):
    """把选中条目的歌词写回卡上。正文以任务结果为准（客户端只传 rels）。
    目标已存在默认跳过，overwrite=True 才覆盖；逐条返回去向 / 跳过 / 失败。"""
    ldir = ''
    if lyric_dir:
        try:
            ldir = norm_rel(lyric_dir)
        except ValueError:
            ldir = ''
    where = where if where in ('same', 'lrc', 'root') else 'same'
    by_rel = {it['rel']: it for it in items or []}
    saved, skipped, errors = [], [], []
    for rel in rels or []:
        rel = str(rel or '').replace('\\', '/').strip('/')
        it = by_rel.get(rel)
        if not it or not it.get('text'):
            skipped.append({'rel': rel, 'why': '没有歌词正文'})
            continue
        to = _dest_for(rel, where, ldir)
        r = save(root, to, it['text'], overwrite=overwrite)
        if r.get('ok'):
            saved.append({'rel': rel, 'to': to, 'bytes': r.get('bytes') or 0})
        elif r.get('conflict'):
            skipped.append({'rel': rel, 'to': to, 'why': '目标已存在'})
        else:
            errors.append({'rel': rel, 'error': r.get('error') or '写入失败'})
    return {'ok': True, 'saved': saved, 'skipped': skipped, 'errors': errors}
