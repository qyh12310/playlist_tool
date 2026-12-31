# -*- coding: utf-8 -*-
"""HTTP 服务与路由：界面取数据、扫描、保存、查重、恢复都走这里的 /api/*。"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

from cleanup import (find_empty_dirs, move_dirs, purge_dirs, restore_dirs,
                     trash_stat)
from config import APP_VERSION, AUDIO_EXTS, TAG_VER, TAG_WORKERS
from core import cache_file, list_drives, load_cache, pick_folder
from dupes import (DUP_OPTS_DEFAULT, _dnorm, _dup_parts, find_duplicates,
                   move_dupes, purge_dupes, restore_dupes, review_stat)
from indexer import (JOBS, _job_new, _repair_worker, _retag_worker, _scan_worker,
                     _verify_worker)
import lyrics as lyriclib
from m3u import (M3U_LIMIT, build_lines, find_m3u, missing_rels, norm_sep,
                 parse_m3u, read_any, replace_rels, rewrite_one,
                 rewrite_one_preview, write_text)
from webui import HTML

# ---------------------------------------------------------------- m3u 失效项找替代
# 场景：老 m3u 里的文件被挪了目录、或者删掉原版只留了别的版本。载入时把「缺」的条目
# 拿去索引里找同曲候选，界面上可以一条条换成候选路径。
_NUM_PREFIX = re.compile(r'^\s*\d{1,3}\s*[\.\)\-_、]\s*')
_BR_PREFIX = re.compile(r'^\s*[\[【(（][^\]】)）]{0,24}[\]】)）]\s*')


def _guess_title(rel):
    """从路径猜歌名：去扩展名，再剥掉前导的「01.」「[Hi-Res]」「(1)」这类前缀"""
    n = os.path.splitext(rel.rsplit('/', 1)[-1])[0]
    for _ in range(3):
        old = n
        n = _BR_PREFIX.sub('', _NUM_PREFIX.sub('', n))
        if n == old:
            break
    return n.strip()


# 名字里的分隔横线。中文/日文曲库里「歌手 - 歌名」是最常见的文件名写法，不拆掉歌手段
# 就永远对不上索引里的标签标题（`Roselia - BLACK SHOUT` vs `BLACK SHOUT`）。
# 松的一档要求至少一侧有空格，这样 Neo-Aspect / Hey-day / R·I·O·T 这类名字不会被拆坏。
_DASH_LOOSE = re.compile(r'\s+[-–—－]\s*|\s*[-–—－]\s+')
_DASH_TIGHT = re.compile(r'[-–—－]')
# 与 dupes._dup_parts 内部的 key() 保持一致：去标点、去空格、大小写归一（_dnorm 已做）
_KEY_DROP = re.compile(r'[\-–—_\.,!?\'"`~:;；、·/\\|。，．・（）「」『』〈〉《》【】〔〕…‥]+')


def _match_key(s):
    """把一个已剥前缀的名字压成可比较的 key：抹掉版本括号、标点、空格、大小写"""
    if not s:
        return ''
    b = _dup_parts(s, DUP_OPTS_DEFAULT)['base']
    return re.sub(r'\s+', '', _KEY_DROP.sub('', b))


def _name_keys(s, tight=False):
    """一个名字 → 若干可比 key，按可信度从高到低。
    整串最可信；其次「第一个横线之后」「最后一个横线之后」（歌手名在前是主流命名法）。
    tight=True 时再补一档「两侧都没空格的横线」，只给查询端用：索引端的名字本身可能
    带连字符（Neo-Aspect），拆了会产生大量噪音 key。"""
    out, seen = [], set()

    def add(x):
        if not x:
            return
        k = _match_key(x)
        if k and k not in seen:
            seen.add(k)
            out.append(k)

    add(s)
    parts = _DASH_LOOSE.split(s)
    if len(parts) >= 2:
        add(_DASH_LOOSE.split(s, 1)[1])
        add(parts[-1])
    elif tight:
        parts = _DASH_TIGHT.split(s)
        if len(parts) >= 2:
            add(_DASH_TIGHT.split(s, 1)[1])
            add(parts[-1])
    return out


def _alt_index(files):
    """歌名 key → 文件列表。每个文件同时用标签标题和文件名建 key，
    文件名再拆出「横线之后」的歌手段，所以带不带 artist 前缀都能互相命中。"""
    by_key = {}
    for f in files:
        t = f.get('tag') or {}
        for v in (t.get('title') or '', _guess_title(f['rel'])):
            if not v:
                continue
            for k in _name_keys(v):
                lst = by_key.setdefault(k, [])
                if not lst or lst[-1] is not f:
                    lst.append(f)
    return by_key


def _alts_for(rel, tag_title, idx, limit=3):
    by_key = idx
    out, seen = [], set()
    same_dir = rel.rsplit('/', 1)[0] if '/' in rel else ''

    def push(f, why):
        if f['rel'] == rel or f['rel'] in seen:
            return
        seen.add(f['rel'])
        t = f.get('tag') or {}
        title = t.get('title') or ''
        # 候选本身带 (Live) / (remix) / (パラレルver.) 这类标记 → 排到原版后面去，
        # 不然「Blessing Chord」第一个推荐会是「Blessing Chord (パラレルver.)」
        ver = bool(_dup_parts(title, DUP_OPTS_DEFAULT)['sig']) if title else False
        out.append({'rel': f['rel'], 'why': why,
                    'title': title or (f.get('name') or '').rsplit('.', 1)[0],
                    'artist': t.get('artist') or '', 'album': t.get('album') or '',
                    'dur': t.get('dur') or 0, 'size': f.get('size') or 0, 'ver': ver,
                    'sameDir': bool(same_dir) and f['rel'].rsplit('/', 1)[0] == same_dir})

    nm = _guess_title(rel)
    exact = _match_key(nm) if nm else ''
    keys = _name_keys(nm, tight=True) if nm else []
    if tag_title:                      # 失效项还在索引里时，它自己的标签标题最准
        for k in _name_keys(tag_title, tight=True):
            if k not in keys:
                keys.append(k)
    for k in keys:
        for f in by_key.get(k, []):
            # 只拆掉了歌手前缀、歌名一字不差 → 仍算「同名」，比「同曲」更有底
            same_name = k == exact or _match_key(_guess_title(f['rel'])) == k
            push(f, '同名' if same_name else '同曲')
    # 同目录优先（多半只是挪了文件夹）→ 原版优先于版本 → 同名 → 路径短的
    out.sort(key=lambda x: (not x['sameDir'], x['ver'], x['why'] != '同名', len(x['rel'])))
    return out[:limit]


class Handler(BaseHTTPRequestHandler):

    server_version = 'M3UTool/1.0'

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _local_only(self):
        """只服务本机页面。监听 127.0.0.1 挡不住两类 drive-by 攻击，必须再验：
        ① DNS rebinding：恶意域名解析到 127.0.0.1 后，浏览器会带着它的 Host 来，
           所以 Host 必须是本机地址 + 本服务实际端口；
        ② 跨站简单请求：text/plain 的 POST 不触发 CORS 预检，能直接打到本服务
           （实测可驱动 /api/dupes_move 移文件）。强制 application/json 后，
           跨站 fetch 发这个类型会先预检，我们没有 CORS 头，预检失败即被浏览器拦下。
        Origin/Referer 出现时必须是本服务自己的源；都不带（curl 之类）则放行。"""
        port = self.server.server_address[1]
        host = (self.headers.get('Host') or '').lower()
        if host not in ('127.0.0.1:%d' % port, 'localhost:%d' % port,
                        '127.0.0.1', 'localhost', '[::1]:%d' % port, '::1'):
            return False
        for h in ('Origin', 'Referer'):
            v = self.headers.get(h)
            if not v:
                continue
            u = urlparse(v)
            if u.hostname not in ('127.0.0.1', 'localhost', '::1'):
                return False
            if u.port not in (None, port):
                return False
        return True

    def do_GET(self):
        if not self._local_only():
            self._send(403, 'forbidden', 'text/plain; charset=utf-8')
            return
        path = urlparse(self.path).path
        if path in ('/', '/index.html'):
            self._send(200, HTML.replace('__VER__', APP_VERSION), 'text/html; charset=utf-8')
        elif path == '/api/drives':
            self._json({'drives': list_drives()})
        else:
            self._send(404, 'not found', 'text/plain; charset=utf-8')

    def do_POST(self):
        if not self._local_only():
            self._json({'error': '只接受本机请求'}, 403)
            return
        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if ctype != 'application/json':
            self._json({'error': '只接受 application/json'}, 403)
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            self._json(self.route(urlparse(self.path).path, data))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._json({'error': '%s: %s' % (type(e).__name__, e)}, 500)

    # -- 业务路由
    def route(self, path, d):
        if path == '/api/drives':
            return {'drives': list_drives()}

        if path == '/api/scan':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            c = load_cache(root)
            if not c:
                return {'cached': False, 'count': 0, 'files': []}
            files = c['files']
            return {'root': os.path.abspath(root), 'files': files, 'count': len(files),
                    'cached': True, 'ts': c.get('ts'), 'vol': c.get('vol', ''),
                    'tagged': sum(1 for f in files if (f.get('tag') or {}).get('title')),
                    'timed': sum(1 for f in files if (f.get('tag') or {}).get('dur')),
                    'bad': c.get('bad', 0),
                    # 缓存是哪一版解析器写的；低于当前值就说明该重读标签了
                    'tagver': c.get('tagver') or 0, 'tagver_now': TAG_VER}

        if path == '/api/scan_start':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            sub = (d.get('sub') or '').replace('\\', '/').strip('/')
            job = _job_new('scan', os.path.abspath(root), sub)
            threading.Thread(
                target=_scan_worker,
                args=(job, int(d.get('workers') or TAG_WORKERS), bool(d.get('tags', True))),
                daemon=True).start()
            return {'job': job['id']}

        if path == '/api/repair_tags':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            job = _job_new('repair', os.path.abspath(root), '')
            threading.Thread(target=_repair_worker,
                             args=(job, int(d.get('workers') or TAG_WORKERS)),
                             daemon=True).start()
            return {'job': job['id']}

        if path == '/api/retag':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            job = _job_new('retag', os.path.abspath(root), '')
            threading.Thread(target=_retag_worker,
                             args=(job, int(d.get('workers') or TAG_WORKERS)),
                             daemon=True).start()
            return {'job': job['id']}

        if path == '/api/verify_index':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            job = _job_new('verify', os.path.abspath(root), '')
            threading.Thread(target=_verify_worker,
                             args=(job, int(d.get('workers') or TAG_WORKERS)),
                             daemon=True).start()
            return {'job': job['id']}

        if path == '/api/scan_status':
            job = JOBS.get(d.get('id') or '')
            if not job:
                return {'error': '任务不存在或已结束'}
            return {'id': job['id'], 'kind': job['kind'], 'phase': job['phase'],
                    'found': job['found'],
                    'done': job['done'], 'total': job['total'], 'bad': job['bad'],
                    'current': job['current'],
                    'elapsed': round((job['t1'] or time.time()) - job['t0'], 1),
                    'count': len(job['files']), 'added': job['added'],
                    'removed': job.get('removed', 0),
                    'error': job['error']}

        if path == '/api/scan_cancel':
            job = JOBS.get(d.get('id') or '')
            if job:
                job['cancel'] = True
            return {'ok': True}

        if path == '/api/cache_clear':
            root = d.get('root') or ''
            p = cache_file(root)
            try:
                if os.path.isfile(p):
                    os.remove(p)
                return {'ok': True}
            except Exception as e:
                return {'error': str(e)}

        if path == '/api/dupes':
            return find_duplicates(d.get('root') or '', d.get('opts') or {})

        if path == '/api/dupes_review':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return review_stat(root)

        if path == '/api/dupes_restore':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return restore_dupes(root, d.get('dests') or None)

        if path == '/api/dupes_purge':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            dests = [str(x) for x in (d.get('dests') or []) if x]
            if not dests:
                return {'error': '没勾选文件'}
            return purge_dupes(root, dests)

        if path == '/api/dupes_move':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            rels = [str(x) for x in (d.get('rels') or []) if x]
            if not rels:
                return {'error': '没勾选文件'}
            return move_dupes(root, rels, d.get('dest') or '_dupes_review')

        if path == '/api/empty_dirs':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            return find_empty_dirs(root, d.get('opts') or None)

        if path == '/api/empty_move':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            rels = [str(x) for x in (d.get('rels') or []) if x]
            if not rels:
                return {'error': '没勾选目录'}
            return move_dirs(root, rels, d.get('dest') or '_empty_trash')

        if path == '/api/empty_trash':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return trash_stat(root)

        if path == '/api/empty_restore':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return restore_dirs(root, d.get('dests') or None)

        if path == '/api/empty_purge':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            dests = [str(x) for x in (d.get('dests') or []) if x]
            if not dests:
                return {'error': '没勾选目录'}
            return purge_dirs(root, dests)

        if path == '/api/find_m3u':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            items = find_m3u(root)
            return {'items': items, 'count': len(items),
                    'truncated': len(items) >= M3U_LIMIT}

        if path == '/api/save':
            root = os.path.abspath(d.get('root') or '')
            rels = d.get('rels') or []
            d['sep'] = (d.get('sep') or '\\')[0]
            if not os.path.isdir(root) or not rels:
                return {'error': '缺少卡根目录或歌曲列表'}
            overwrite = (d.get('overwrite') or '').strip()
            rn = os.path.normcase(root).rstrip(os.sep)
            if overwrite:                      # 覆盖刚载入的那个 m3u
                target = os.path.normpath(os.path.abspath(overwrite))
                if not os.path.normcase(target).startswith(rn + os.sep):
                    return {'error': '只能覆盖当前卡上的文件'}
                if not os.path.isfile(target):
                    return {'error': '原文件已不存在：%s' % target}
                out_dir = os.path.dirname(target)
            else:
                out_dir = d.get('out_dir') or ''
                out_dir = os.path.normpath(out_dir if out_dir else root)
                if not os.path.isabs(out_dir):
                    # 相对输出目录不许指向卡外（自定义绝对路径是「保存到自定义」功能，放行）
                    if '..' in out_dir.replace('\\', '/').split('/'):
                        return {'error': '输出目录不能指向卡外'}
                    out_dir = os.path.join(root, out_dir)
                name = (d.get('name') or 'Playlist1').strip()
                # name 必须是纯文件名：带分隔符或 .. 能写出卡外（覆盖分支有卡内
                # 校验，另存分支没有，v1.7.3 前实测 name='..\\..\\x' 可越界写盘）
                if not name or re.search(r'[\\/:*?"<>|]', name) or not name.rstrip('. '):
                    return {'error': '文件名只能是纯文件名，不能带路径分隔符'}
                ext = d.get('ext') or '.m3u'
                if not name.lower().endswith(('.m3u', '.m3u8')):
                    name += ext
                os.makedirs(out_dir, exist_ok=True)
                target = os.path.join(out_dir, name)
            lines, warns = build_lines(
                rels, root, out_dir, d.get('mode', 'device'), d.get('prefix', 'A:'),
                d.get('sep', '\\'), d.get('header', 'none'))
            miss = missing_rels(rels, root)
            if d.get('dry_run'):
                return {'lines': lines[:400], 'warns': warns, 'target': target,
                        'count': len(rels), 'missing': miss,
                        'exists': os.path.isfile(target)}
            backup = ''
            if os.path.isfile(target):         # 覆盖前留一份 .bak，避免手滑
                bak = target + '.bak'
                if not os.path.exists(bak):
                    try:
                        shutil.copy2(target, bak)
                        backup = os.path.basename(bak)
                    except OSError:
                        pass
            size = write_text(target, lines, d.get('encoding', 'utf-8'),
                              bool(d.get('crlf', True)))
            return {'ok': True, 'path': target, 'count': len(rels),
                    'bytes': size, 'warns': warns, 'preview': lines[:6],
                    'missing': miss, 'backup': backup, 'overwrote': bool(overwrite)}

        if path == '/api/check_missing':
            # 保存前先问一句「还有几条指向不存在的文件」。独立成一个只读接口，
            # 免得为了做检查去跑一遍 dry_run（那会顺手 makedirs 输出目录）。
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            rels = [str(x) for x in (d.get('rels') or []) if x]
            miss = missing_rels(rels, root)
            return {'count': len(rels), 'missing': miss}

        if path == '/api/m3u_load':
            root = os.path.abspath(d.get('root') or '')
            p = d.get('path') or ''
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            if not os.path.isfile(p):
                return {'error': '文件不存在：%s' % p}
            r = parse_m3u(p, root)
            c = load_cache(root) or {'files': []}
            by_rel = {f['rel']: f for f in c['files']}
            for e in r['entries']:
                e['ok'] = os.path.isfile(os.path.join(root, e['rel'].replace('/', os.sep)))
                f = by_rel.get(e['rel'])
                e['indexed'] = bool(f)
                t = (f or {}).get('tag') or {}
                e['title'] = t.get('title') or e['rel'].split('/')[-1]
                e['artist'] = t.get('artist') or ''
                e['dur'] = t.get('dur') or 0
            r['missing'] = sum(1 for e in r['entries'] if not e['ok'])
            r['not_indexed'] = sum(1 for e in r['entries'] if not e['indexed'])
            miss = [e for e in r['entries'] if not e['ok']]
            if miss:
                idx = _alt_index(c['files'])
                for e in miss:
                    title = ((by_rel.get(e['rel']) or {}).get('tag') or {}).get('title') or ''
                    e['alts'] = _alts_for(e['rel'], title, idx)
                r['fixable'] = sum(1 for e in miss if e.get('alts'))
            else:
                r['fixable'] = 0
            return r

        if path == '/api/m3u_check':
            # 全卡播放列表体检：一次扫出每个 m3u 的死链，并给死链找同曲候选。
            # 只读，不写任何文件；修复走 /api/m3u_fix。
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            crn = os.path.normcase(root).rstrip(os.sep) + os.sep
            if d.get('paths'):
                items = []
                for p in d['paths']:
                    if not os.path.normcase(os.path.abspath(p)).startswith(crn):
                        continue
                    if os.path.isfile(p):
                        items.append({'path': p})
            else:
                items = find_m3u(root)
            c = load_cache(root)
            files = c['files'] if c else []
            by_rel = {f['rel']: f for f in files}
            idx = _alt_index(files) if files else {}
            results, n_ent, n_miss, n_fix = [], 0, 0, 0
            for m in items:
                p = m['path']
                try:
                    r = parse_m3u(p, root)
                except Exception as e:
                    results.append({'path': p, 'name': os.path.basename(p),
                                    'error': '%s: %s' % (type(e).__name__, e)})
                    continue
                miss = []
                for e in r['entries']:
                    if os.path.isfile(os.path.join(root, e['rel'].replace('/', os.sep))):
                        continue
                    title = ((by_rel.get(e['rel']) or {}).get('tag') or {}).get('title') or ''
                    miss.append({'rel': e['rel'], 'alts': _alts_for(e['rel'], title, idx) if idx else []})
                fixable = sum(1 for x in miss if x['alts'])
                results.append({
                    'path': p, 'rel': r['rel'], 'name': r['name'],
                    'count': r['count'], 'missing': len(miss), 'fixable': fixable,
                    'unresolved': len(r['unresolved']), 'encoding': r['encoding'],
                    # 明细上限 200 条，超出必须明说（截断不许静默）
                    'missing_items': miss[:200], 'missing_more': max(0, len(miss) - 200),
                })
                n_ent += r['count']
                n_miss += len(miss)
                n_fix += fixable
            return {'ok': True, 'items': results, 'count': len(results),
                    'entries': n_ent, 'missing': n_miss, 'fixable': n_fix,
                    'has_index': bool(files),
                    'truncated': not d.get('paths') and len(items) >= M3U_LIMIT}

        if path == '/api/m3u_fix':
            # 体检后的批量换版本：把死链换成选中的候选路径，保留原行写法。
            # 与 /api/rewrite 同口径：只动当前卡上的列表。
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            crn = os.path.normcase(root).rstrip(os.sep) + os.sep
            fixes = d.get('fixes') or []
            if not fixes:
                return {'error': '没有要修复的列表'}
            results = []
            for fx in fixes:
                p = str(fx.get('path') or '')
                if not os.path.normcase(os.path.abspath(p)).startswith(crn):
                    results.append({'path': p, 'error': '只能修复当前卡上的列表'})
                    continue
                if not os.path.isfile(p):
                    results.append({'path': p, 'error': '文件不存在'})
                    continue
                mapping = {}
                for ch in fx.get('changes') or []:
                    a = str(ch.get('from') or '').replace('\\', '/').strip('/')
                    b = str(ch.get('to') or '').replace('\\', '/').strip('/')
                    if a and b:
                        mapping[a] = b
                if not mapping:
                    results.append({'path': p, 'error': '没有选中任何替换'})
                    continue
                try:
                    results.append(replace_rels(p, root, mapping, bool(d.get('backup', True))))
                except Exception as e:
                    results.append({'path': p, 'error': '%s: %s' % (type(e).__name__, e)})
            return {'results': results}

        if path == '/api/rewrite':
            paths = d.get('paths') or []
            card_root = d.get('card_root') or ''
            if not os.path.isdir(card_root):
                return {'error': '卡根目录无效'}
            crn = os.path.normcase(os.path.abspath(card_root)).rstrip(os.sep) + os.sep
            dry = bool(d.get('dry_run'))
            results = []
            for p in paths:
                # 只重写当前卡上的列表：这个接口会写文件，路径不限卡内就等于
                # 给了一个「改写任意文本文件」的口子（与 /api/save 覆盖分支同口径）
                if not os.path.normcase(os.path.abspath(p)).startswith(crn):
                    results.append({'path': p, 'error': '只能重写当前卡上的列表'})
                    continue
                if not os.path.isfile(p):
                    results.append({'path': p, 'error': '文件不存在'})
                    continue
                if dry:
                    lines, enc = read_any(p)
                    tmp = rewrite_one_preview(p, lines, card_root,
                                              d.get('mode', 'device'), d.get('prefix', 'A:'),
                                              d.get('sep', '\\'))
                    results.append(tmp)
                else:
                    results.append(rewrite_one(
                        p, card_root, d.get('mode', 'device'), d.get('prefix', 'A:'),
                        d.get('sep', '\\'), d.get('encoding', 'utf-8'),
                        bool(d.get('backup', True))))
            return {'results': results}

        if path == '/api/pick_folder':
            return {'path': pick_folder(d.get('initial') or '')}

        if path == '/api/play':
            # 用系统默认播放器打开音频文件（可一次给一串，由播放器自己排队）。只允许
            # 白名单扩展名，且解析后必须还在卡根目录内 —— 否则就等于给自己开了一个
            # 「运行任意文件」的后门。
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            rels = d.get('rels')
            if not isinstance(rels, list):        # 老前端只传单个 rel
                rels = [d.get('rel') or '']
            rels = [str(x or '') for x in rels]
            if not rels:
                return {'error': '没有可播放的文件'}
            if not hasattr(os, 'startfile'):
                return {'error': '这个系统不支持直接唤起播放器'}
            skipped, todo = [], []
            for rel in rels:
                rel = rel.replace('\\', '/').strip('/')
                p = os.path.abspath(os.path.join(root, rel.replace('/', os.sep)))
                try:
                    inside = os.path.commonpath([p, root]) == root
                except ValueError:
                    inside = False
                if (not inside or not os.path.isfile(p)
                        or os.path.splitext(p)[1].lower() not in AUDIO_EXTS):
                    skipped.append(rel)
                    continue
                todo.append(p)
            if not todo:
                return {'error': ('文件不存在或不是音频' if len(rels) == 1
                                  else '这些路径都不在卡上或不是音频文件')}
            # 交给播放器这一步可能很慢（每首一次 ShellExecute，播放器忙着时会阻塞），
            # 一次性给几百首就把请求拖住了：先回话，再在后台慢慢递过去。
            def _handoff(paths):
                for p in paths:
                    try:
                        os.startfile(p)              # Windows：交给关联程序
                    except Exception:
                        pass
            threading.Thread(target=_handoff, args=(todo,), daemon=True).start()
            played = len(todo)
            return {'ok': True, 'played': played, 'skipped': skipped[:50],
                    'skipped_count': len(skipped)}

        # ---- 歌词：扫描定位 / 在线搜索 / 写入 / 移动改名 / 读取 ----
        if path == '/api/lyrics_scan':
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            c = load_cache(root)
            if not c:
                return {'error': '还没有这个卡的索引，先在页① 点「扫描 / 载入」'}
            return lyriclib.scan(root, c['files'], d.get('lyric_dir') or '')

        if path == '/api/lyric_search':
            return lyriclib.search(d.get('keyword') or '', int(d.get('limit') or 8))

        if path == '/api/lyric_fetch':
            return lyriclib.fetch(d.get('src') or '', d.get('id') or '', d.get('dur') or 0,
                                  d.get('alts') or [])

        if path == '/api/lyric_save':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return lyriclib.save(root, d.get('path') or '', d.get('text') or '',
                                 bool(d.get('overwrite')))

        if path == '/api/lyric_move':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return lyriclib.move(root, d.get('from') or '', d.get('to') or '',
                                 bool(d.get('overwrite')))

        if path == '/api/lyric_read':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return lyriclib.read(root, d.get('path') or '')

        if path == '/api/lyric_orphan_match':
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            c = load_cache(root)
            if not c:
                return {'error': '还没有这个卡的索引，先在页① 点「扫描 / 载入」'}
            lyric_dir = d.get('lyric_dir') or ''
            s = lyriclib.scan(root, c['files'], lyric_dir)
            orphan_set = {o['p'] for o in s['orphans']}
            wanted = []
            for x in d.get('orphans') or []:
                try:
                    x = lyriclib.norm_rel(x)
                except ValueError:
                    continue
                if x in orphan_set and x not in wanted:
                    wanted.append(x)
            if not wanted:
                return {'error': '没有选中仍处于闲置状态的歌词'}
            where = d.get('where') if d.get('where') in ('same', 'root') else 'same'
            ldir = lyric_dir or s['lyric_dir']
            plan = lyriclib.plan_orphans(root, c['files'], wanted, s['matched'], where, ldir)
            if d.get('dry_run'):
                return {'ok': True, 'where': where, 'lyric_dir': ldir, 'items': plan}
            hide_unmatched = bool(d.get('hide_unmatched'))
            moved, hidden, errors, done = 0, 0, [], []
            for it in plan:
                if it['status'] == 'match':
                    if it.get('exists'):
                        errors.append({'from': it['from'], 'error': '目标已存在：' + it['to']})
                        continue
                    r = lyriclib.move(root, it['from'], it['to'])
                    if r.get('ok'):
                        moved += 1
                        done.append({'from': it['from'], 'to': it['to'], 'action': 'move'})
                    else:
                        errors.append({'from': it['from'], 'error': r.get('error') or '移动失败'})
                elif hide_unmatched:
                    r = lyriclib.hide_one(root, it['from'])
                    if r.get('ok'):
                        hidden += 1
                        done.append({'from': it['from'], 'to': r['to'], 'action': 'hide'})
                    else:
                        errors.append({'from': it['from'], 'error': r.get('error') or '隐藏失败'})
            return {'ok': True, 'moved': moved, 'hidden': hidden, 'errors': errors, 'done': done}

        if path == '/api/lyric_hide':
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            paths = d.get('paths') or d.get('orphans') or []
            return lyriclib.hide_many(root, paths)

        # ---- 歌词：批量补齐缺词（后台任务 + 预览 + 批量保存） ----
        if path == '/api/lyric_batch_start':
            root = os.path.abspath(d.get('root') or '')
            if not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            if not load_cache(root):
                return {'error': '还没有这个卡的索引，先在页① 扫描 / 载入'}
            where = d.get('where') if d.get('where') in ('same', 'lrc', 'root') else 'same'
            try:
                delay = max(0.0, min(5.0, float(d.get('delay') if d.get('delay') is not None else 0.5)))
            except (TypeError, ValueError):
                delay = 0.5
            job = _job_new('lybatch', root, '')
            threading.Thread(target=lyriclib.batch_worker, args=(job,),
                             kwargs={'where': where, 'lyric_dir': d.get('lyric_dir') or '',
                                     'delay': delay, 'rels': d.get('rels') or None},
                             daemon=True).start()
            return {'job': job['id']}

        if path == '/api/lyric_batch_status':
            job = JOBS.get(d.get('id') or '')
            if not job or job.get('kind') != 'lybatch':
                return {'error': '任务不存在或已结束'}
            items = job.get('items') or []
            counts = {k: sum(1 for x in items if x.get('status') == k)
                      for k in ('ok', 'suspect', 'none', 'error')}
            return {'id': job['id'], 'phase': job['phase'],
                    'done': job['done'], 'total': job['total'],
                    'current': job['current'], 'counts': counts,
                    'skipped_instr': job.get('skipped_instr', 0),
                    'elapsed': round((job['t1'] or time.time()) - job['t0'], 1),
                    'error': job['error']}

        if path == '/api/lyric_batch_result':
            job = JOBS.get(d.get('id') or '')
            if not job or job.get('kind') != 'lybatch':
                return {'error': '任务不存在或已结束'}
            # 正文可能几 KB 一条，几千首就是几十 MB：列表只给预览，全文走 lyric_batch_text
            items = []
            for it in job.get('items') or []:
                x = {k: v for k, v in it.items() if k != 'text'}
                text = it.get('text') or ''
                x['chars'] = len(text)
                x['preview'] = text.lstrip('\ufeff \t\r\n')[:160]
                items.append(x)
            return {'ok': True, 'phase': job['phase'], 'items': items,
                    'skipped_instr': job.get('skipped_instr', 0)}

        if path == '/api/lyric_batch_text':
            job = JOBS.get(d.get('id') or '')
            if not job or job.get('kind') != 'lybatch':
                return {'error': '任务不存在或已结束'}
            rel = str(d.get('rel') or '').replace('\\', '/').strip('/')
            for it in job.get('items') or []:
                if it['rel'] == rel:
                    if not it.get('text'):
                        return {'error': '这一条没有歌词正文'}
                    return {'ok': True, 'rel': rel, 'text': it.get('text') or ''}
            return {'error': '这一条没有结果'}

        if path == '/api/lyric_batch_apply':
            job = JOBS.get(d.get('id') or '')
            if not job or job.get('kind') != 'lybatch':
                return {'error': '任务不存在或已结束'}
            rels = [str(x) for x in (d.get('rels') or []) if x]
            if not rels:
                return {'error': '没有勾选要保存的条目'}
            where = d.get('where') if d.get('where') in ('same', 'lrc', 'root') else 'same'
            return lyriclib.batch_apply(job['root'], job.get('items') or [], rels,
                                        where, d.get('lyric_dir') or '',
                                        bool(d.get('overwrite')))

        if path == '/api/reveal':
            p = d.get('path') or ''
            try:
                if os.path.exists(p):
                    subprocess.Popen(['explorer', '/select,', os.path.normpath(p)])
                    return {'ok': True}
            except Exception as e:
                return {'error': str(e)}
            return {'error': '不存在'}

        return {'error': 'unknown api'}
