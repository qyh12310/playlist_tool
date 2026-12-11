# -*- coding: utf-8 -*-
"""「载入已有 m3u 再另存/覆盖」回归：假卡 + 一份混合写法的 m3u，
验证路径解析（设备路径 / 相对路径 / 缺失文件 / UNC）、载入接口、
覆盖写回（自动 .bak）与另存（同名时也自动 .bak）。跑完自动清理。"""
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
from m3u import parse_m3u  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_m3uedit')
CARD = os.path.join(BASE, 'card')
PORT = 8792
ok = fail = 0

M3U = """#EXTM3U
A:\\AlbumA\\01.wav
AlbumA/02.wav
AlbumC/gone.wav
\\\\nas\\share\\x.wav
#EXTINF:123,Foo
A:\\AlbumB\\03.wav
"""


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


def put(rel, data=b'RIFF' + b'\x00' * 60):
    full = os.path.join(CARD, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'wb').write(data)
    return full


shutil.rmtree(BASE, ignore_errors=True)
put('AlbumA/01.wav')
put('AlbumA/02.wav')
put('AlbumB/03.wav')
m3u_path = put('MyList.m3u', M3U.encode('utf-8'))
files = [{'rel': r, 'dir': r.rsplit('/', 1)[0], 'name': r.rsplit('/', 1)[1],
          'ext': '.wav', 'size': 64, 'tag': {'title': r, 'artist': 'A'}}
         for r in ('AlbumA/01.wav', 'AlbumA/02.wav', 'AlbumB/03.wav')]
save_cache(CARD, files)
print('假卡：3 首 + 1 份 m3u')

# 直接测解析
p = parse_m3u(m3u_path, CARD)
rels = [e['rel'] for e in p['entries']]
check('解析出 4 条曲目（01 / 02 / gone / 03）', p['count'] == 4, p['count'])
check('设备路径映射正确', rels[0] == 'AlbumA/01.wav', rels)
check('相对路径按 m3u 所在目录解析', rels[1] == 'AlbumA/02.wav', rels)
check('缺文件的那行也保留', rels[2] == 'AlbumC/gone.wav', rels)
check('#EXTINF 之后的路径照常解析', rels[3] == 'AlbumB/03.wav', rels)
check('UNC 行被跳过', len(p['unresolved']) == 1 and p['unresolved'][0].startswith('\\\\'), p['unresolved'])
check('认出 #EXTM3U 头', p['has_extm3u'], p['header'])

srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

j = post('/api/m3u_load', {'root': CARD, 'path': m3u_path})
check('接口返回 4 首', j.get('count') == 4, j.get('count'))
check('缺 1 首被标出', j.get('missing') == 1, j.get('missing'))
check('索引命中 2 首', j.get('not_indexed') == 1, j.get('not_indexed'))
by = {e['rel']: e for e in j['entries']}
check('存在的文件 ok=True', by['AlbumA/01.wav']['ok'] is True, by.get('AlbumA/01.wav'))
check('删掉的那个 ok=False', by['AlbumC/gone.wav']['ok'] is False, by.get('AlbumC/gone.wav'))
check('曲名从索引里取到', by['AlbumA/01.wav']['title'] == 'AlbumA/01.wav', by.get('AlbumA/01.wav'))

# 覆盖原文件
before = open(m3u_path, encoding='utf-8').read()
j2 = post('/api/save', {'root': CARD, 'rels': ['AlbumB/03.wav', 'AlbumA/01.wav'],
                        'overwrite': m3u_path, 'mode': 'device', 'prefix': 'A:',
                        'sep': '\\', 'encoding': 'utf-8', 'header': 'none'})
check('覆盖成功', j2.get('ok') and j2.get('overwrote') is True, j2)
check('写了 2 首', j2.get('count') == 2, j2.get('count'))
check('返回里带备份名', j2.get('backup') == 'MyList.m3u.bak', j2.get('backup'))
after = open(m3u_path, encoding='utf-8').read()
check('内容只剩新写的两行', after.strip().splitlines() ==
      ['A:\\AlbumB\\03.wav', 'A:\\AlbumA\\01.wav'], after)
bak = open(m3u_path + '.bak', encoding='utf-8').read()
check('备份保留原内容', bak == before, bak[:40])

# 另存：目标不存在 → 不该产生 .bak
j3 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/02.wav'], 'out_dir': '',
                        'name': 'NewList', 'mode': 'device', 'prefix': 'A:',
                        'sep': '\\', 'encoding': 'utf-8', 'header': 'extm3u'})
check('另存成功', j3.get('ok') and j3.get('overwrote') is False, j3)
check('新文件无备份', not os.path.exists(j3['path'] + '.bak'), j3.get('backup'))
check('头部带 #EXTM3U', open(j3['path'], encoding='utf-8').read().startswith('#EXTM3U'))

# 另存到同名（再存一次）→ 自动备份，不覆盖掉原内容
j4 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav'], 'out_dir': '',
                        'name': 'NewList', 'mode': 'device', 'prefix': 'A:',
                        'sep': '\\', 'encoding': 'utf-8', 'header': 'none'})
check('重名保存会备份', j4.get('backup') == 'NewList.m3u.bak', j4.get('backup'))
check('备份内容是上一版', '#EXTM3U' in open(j4['path'] + '.bak', encoding='utf-8').read())

# 越界保护：不让覆盖卡外的文件
outside = os.path.join(BASE, 'outside.m3u')
open(outside, 'w', encoding='utf-8').write('x')
j5 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav'], 'overwrite': outside})
check('卡外文件拒绝覆盖', 'error' in j5, j5)
check('卡外文件没被动', open(outside, encoding='utf-8').read() == 'x')

srv.shutdown()
try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留：目录', os.path.isdir(BASE), '| 缓存', os.path.exists(cache_file(CARD)))
sys.exit(0 if not fail else 1)
