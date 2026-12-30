# -*- coding: utf-8 -*-
"""「校验索引」回归：假卡 + 假索引，验证
  ① 正常剔除已删除的条目；
  ② 缺失比例超过 30% 时中止、索引一个字都不改（卡没插好/盘符不对的保护）。
跑完自动清理，不碰真卡。"""
import json
import os
import shutil
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import cache_file, save_cache  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_verifytest')
CARD = os.path.join(BASE, 'card')
PORT = 8791
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def post(path, body):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path),
                                 data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def run_verify():
    j = post('/api/verify_index', {'root': CARD, 'workers': 4})
    if j.get('error'):
        return j
    jid = j['job']
    for _ in range(200):
        s = post('/api/scan_status', {'id': jid})
        if s.get('phase') in ('done', 'error', 'cancelled'):
            return s
        threading.Event().wait(0.05)
    return {'phase': 'timeout'}


shutil.rmtree(BASE, ignore_errors=True)
os.makedirs(CARD, exist_ok=True)
files = []
for i in range(20):
    rel = 'disc1/%02d track.wav' % (i + 1)
    full = os.path.join(CARD, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'wb').write(b'RIFF' + b'\x00' * 100)
    files.append({'rel': rel, 'dir': 'disc1', 'name': 'track', 'ext': '.wav',
                  'size': 104, 'tag': {'title': 'T%d' % i, 'artist': 'A'}})
save_cache(CARD, files)
print('假卡：20 首，索引 20 条')

srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

# ① 删 2 个（10%，低于保护线）→ 应当剔除
for i in (3, 17):
    os.remove(os.path.join(CARD, 'disc1', '%02d track.wav' % (i + 1)))
r = run_verify()
check('正常剔除：phase=done', r.get('phase') == 'done', r)
check('剔除 2 条', r.get('removed') == 2, r)
check('索引剩 18 条', r.get('count') == 18, r.get('count'))
c = json.load(open(cache_file(CARD), encoding='utf-8'))
check('磁盘上的缓存也变成 18 条', len(c['files']) == 18, len(c['files']))
check('留下的是存在的那两首以外的',
      'disc1/04 track.wav' not in [f['rel'] for f in c['files']], r)

# ② 再删 8 个（8/18 ≈ 44%，超过 30%）→ 应中止且不动索引
for i in range(8):
    p = os.path.join(CARD, 'disc1', '%02d track.wav' % (i + 1))
    if os.path.exists(p):
        os.remove(p)
r2 = run_verify()
check('超限：phase=error', r2.get('phase') == 'error', r2)
check('错误里提到上限', '上限' in (r2.get('error') or ''), r2.get('error'))
check('超限时不许改索引', r2.get('removed') in (0, None), r2.get('removed'))
c2 = json.load(open(cache_file(CARD), encoding='utf-8'))
check('缓存仍是 18 条（没被清空）', len(c2['files']) == 18, len(c2['files']))

# ③ v1.7.3：后台重读标签按当前缓存增量应用，不复活任务期间被移走的条目
from indexer import _apply_tag_updates  # noqa: E402
from config import TAG_VER  # noqa: E402
c_now = json.load(open(cache_file(CARD), encoding='utf-8'))
have = [f['rel'] for f in c_now['files']]
updates = {('disc1/%02d track.wav' % (i + 1)): {'title': 'NEW%d' % i} for i in range(20)}
_apply_tag_updates(CARD, updates, merge=False, tagver=TAG_VER)
c3 = json.load(open(cache_file(CARD), encoding='utf-8'))
check('retag 不复活已删除的条目', len(c3['files']) == len(have), len(c3['files']))
check('现存条目的标签被整体替换',
      all((f.get('tag') or {}).get('title', '').startswith('NEW') for f in c3['files']), c3['files'][:2])
check('tagver 标到当前', c3['tagver'] == TAG_VER, c3['tagver'])
one = c3['files'][0]['rel']
_apply_tag_updates(CARD, {one: {'artist': 'Z'}}, merge=True)
c4 = json.load(open(cache_file(CARD), encoding='utf-8'))
f0 = [f for f in c4['files'] if f['rel'] == one][0]
check('补全模式保留原有 title', (f0.get('tag') or {}).get('title', '').startswith('NEW'), f0)
check('补全模式补上新 artist', (f0.get('tag') or {}).get('artist') == 'Z', f0)
check('补全不动 tagver', c4['tagver'] == TAG_VER, c4['tagver'])

srv.shutdown()
try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留：目录', os.path.isdir(BASE), '| 缓存', os.path.exists(cache_file(CARD)))
sys.exit(0 if not fail else 1)
