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
import threading
import urllib.parse
import urllib.request

from config import SKIP_DIRS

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
    """列出卡上所有 .lrc（rel，'/' 分隔）。跳过系统/回收目录。"""
    skip = {d.lower() for d in SKIP_DIRS}
    root = os.path.abspath(root)
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if x.lower() not in skip]
        for fn in fns:
            if fn.lower().endswith(LYRIC_EXT):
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
