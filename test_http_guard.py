# -*- coding: utf-8 -*-
"""HTTP 请求来源校验回归：假卡 + 独立端口，验证 Host / Origin / Content-Type 三道闸。
背景：监听 127.0.0.1 挡不住浏览器页面的 drive-by 请求——text/plain 的跨站 POST
是「简单请求」不触发 CORS 预检，实测能驱动 /api/dupes_move 移文件；Host 不校验
则 DNS rebinding 可读可写。跑完自动清理，不碰真卡、不占 8765。"""
import json
import os
import shutil
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import cache_file, save_cache  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_httptest')
CARD = os.path.join(BASE, 'card')
PORT = 8794
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def req(method, path, body=None, ctype='application/json', headers=None):
    h = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        if ctype:
            h['Content-Type'] = ctype
    r = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path),
                               data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8')


shutil.rmtree(BASE, ignore_errors=True)
os.makedirs(os.path.join(CARD, 'A'), exist_ok=True)
open(os.path.join(CARD, 'A', '01.wav'), 'wb').write(b'RIFF' + b'\x00' * 60)
save_cache(CARD, [{'rel': 'A/01.wav', 'dir': 'A', 'name': '01.wav',
                   'ext': 'wav', 'size': 64, 'tag': {'title': 'T'}}])
print('假卡：1 首')

srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

body = {'root': CARD, 'rels': ['A/01.wav']}
code, _ = req('POST', '/api/dupes_move', body, ctype='text/plain')
check('text/plain 的 POST 被拒（跨站简单请求）', code == 403, code)
code, _ = req('POST', '/api/dupes_move', body, ctype=None)
check('不带 Content-Type 的 POST 被拒', code == 403, code)
code, txt = req('POST', '/api/scan', {'root': CARD})
check('正常 JSON POST 放行', code == 200 and 'files' in txt, (code, txt[:60]))
code, _ = req('POST', '/api/scan', {'root': CARD},
              headers={'Origin': 'http://evil.example.com'})
check('跨站 Origin 被拒', code == 403, code)
code, _ = req('POST', '/api/scan', {'root': CARD}, headers={'Origin': 'null'})
check('Origin null 被拒', code == 403, code)
code, _ = req('POST', '/api/scan', {'root': CARD},
              headers={'Origin': 'http://127.0.0.1:%d' % PORT})
check('同源 Origin 放行', code == 200, code)
code, _ = req('POST', '/api/scan', {'root': CARD},
              headers={'Origin': 'http://127.0.0.1:9999'})
check('本机但不同端口 Origin 被拒', code == 403, code)
code, _ = req('POST', '/api/scan', {'root': CARD},
              headers={'Referer': 'http://evil.example.com/x'})
check('跨站 Referer 被拒', code == 403, code)
code, _ = req('GET', '/api/drives', headers={'Host': 'evil.example.com'})
check('DNS rebinding 的 Host 被拒', code == 403, code)
code, _ = req('GET', '/api/drives')
check('正常 GET 放行', code == 200, code)
code, _ = req('GET', '/', headers={'Host': 'localhost:%d' % PORT})
check('localhost Host 放行', code == 200, code)
check('被拒的请求没有产生副作用', os.path.isfile(os.path.join(CARD, 'A', '01.wav')))

srv.shutdown()
try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留：目录', os.path.isdir(BASE), '| 缓存', os.path.exists(cache_file(CARD)))
sys.exit(0 if not fail else 1)