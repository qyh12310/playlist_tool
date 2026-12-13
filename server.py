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
from config import APP_VERSION, TAG_WORKERS
from core import cache_file, list_drives, load_cache, pick_folder
from dupes import (DUP_OPTS_DEFAULT, _dnorm, _dup_parts, find_duplicates,
                   move_dupes, purge_dupes, restore_dupes, review_stat)
from indexer import JOBS, _job_new, _repair_worker, _scan_worker, _verify_worker
from m3u import (build_lines, find_m3u, norm_sep, parse_m3u, read_any,
                 rewrite_one, rewrite_one_preview, write_text)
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


def _alt_index(files):
    """两个索引：按标签标题拆出的「主体」（把 Live / movie ver 合成一曲），按文件名猜的歌名"""
    by_base, by_name = {}, {}
    for f in files:
        title = ((f.get('tag') or {}).get('title') or '').strip()
        if title:
            k = _dup_parts(title, DUP_OPTS_DEFAULT)['base']
            if k:
                by_base.setdefault(k, []).append(f)
        nm = _guess_title(f['rel'])
        if nm:
            by_name.setdefault(_dnorm(nm), []).append(f)
    return by_base, by_name


def _alts_for(rel, tag_title, idx, limit=3):
    by_base, by_name = idx
    out, seen = [], set()
    same_dir = rel.rsplit('/', 1)[0] if '/' in rel else ''

    def push(f, why):
        if f['rel'] == rel or f['rel'] in seen:
            return
        seen.add(f['rel'])
        t = f.get('tag') or {}
        out.append({'rel': f['rel'], 'why': why,
                    'title': t.get('title') or (f.get('name') or '').rsplit('.', 1)[0],
                    'artist': t.get('artist') or '', 'album': t.get('album') or '',
                    'dur': t.get('dur') or 0, 'size': f.get('size') or 0,
                    'sameDir': bool(same_dir) and f['rel'].rsplit('/', 1)[0] == same_dir})

    # 先按文件名精确同名（含只换了扩展名），这是最确定的一档；再按主体找同曲
    nm = _guess_title(rel)
    if nm:
        for f in by_name.get(_dnorm(nm), []):
            push(f, '同名')
    # 失效项本身还在索引里 → 用它自己的标签标题，版本括号会被 _dup_parts 抹平
    if tag_title:
        k = _dup_parts(tag_title, DUP_OPTS_DEFAULT)['base']
        for f in by_base.get(k, []) if k else []:
            push(f, '同曲')
    # 剩下的靠文件名推主体（Live / movie ver 也能对上原曲）
    if nm:
        k = _dup_parts(nm, DUP_OPTS_DEFAULT)['base']
        if k:
            for f in by_base.get(k, []):
                push(f, '同曲')
    # 同目录优先（多半只是挪了文件夹），其余按路径长度
    out.sort(key=lambda x: (not x['sameDir'], x['why'] != '同名', len(x['rel'])))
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

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ('/', '/index.html'):
            self._send(200, HTML.replace('__VER__', APP_VERSION), 'text/html; charset=utf-8')
        elif path == '/api/drives':
            self._json({'drives': list_drives()})
        else:
            self._send(404, 'not found', 'text/plain; charset=utf-8')

    def do_POST(self):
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
                    'bad': c.get('bad', 0)}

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
            return {'items': items, 'count': len(items)}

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
                    out_dir = os.path.join(root, out_dir)
                os.makedirs(out_dir, exist_ok=True)
                name = (d.get('name') or 'Playlist1').strip()
                ext = d.get('ext') or '.m3u'
                if not name.lower().endswith(('.m3u', '.m3u8')):
                    name += ext
                target = os.path.join(out_dir, name)
            lines, warns = build_lines(
                rels, root, out_dir, d.get('mode', 'device'), d.get('prefix', 'A:'),
                d.get('sep', '\\'), d.get('header', 'none'))
            if d.get('dry_run'):
                return {'lines': lines[:400], 'warns': warns, 'target': target,
                        'count': len(rels),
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
                    'backup': backup, 'overwrote': bool(overwrite)}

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

        if path == '/api/rewrite':
            paths = d.get('paths') or []
            card_root = d.get('card_root') or ''
            dry = bool(d.get('dry_run'))
            results = []
            for p in paths:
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
