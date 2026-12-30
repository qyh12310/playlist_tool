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
from m3u import missing_rels, parse_m3u  # noqa: E402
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

# ---- v1.6.7：保存前查死路径 ----
check('missing_rels 只挑出不存在的那条',
      missing_rels(['AlbumA/01.wav', 'AlbumC/gone.wav'], CARD) == ['AlbumC/gone.wav'],
      missing_rels(['AlbumA/01.wav', 'AlbumC/gone.wav'], CARD))
check('missing_rels 空列表返回空', missing_rels([], CARD) == [])
check('missing_rels 认反斜杠写法', missing_rels(['AlbumA\\01.wav'], CARD) == [],
      missing_rels(['AlbumA\\01.wav'], CARD))
j6 = post('/api/check_missing', {'root': CARD,
                                 'rels': ['AlbumA/01.wav', 'AlbumC/gone.wav']})
check('check_missing 接口只报缺的那条', j6.get('missing') == ['AlbumC/gone.wav'], j6)
check('check_missing 带上总数', j6.get('count') == 2, j6)
j7 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav', 'AlbumC/gone.wav'],
                        'out_dir': '', 'name': 'DryList', 'dry_run': True})
check('dry_run 也返回 missing', j7.get('missing') == ['AlbumC/gone.wav'], j7)
check('dry_run 不落盘', not os.path.exists(j7['target']), j7.get('target'))

# ---- v1.6.7：批量播放接口的取舍（这里只测「不该唤起播放器」的分支） ----
j8 = post('/api/play', {'root': CARD, 'rels': ['AlbumC/gone.wav']})
check('play 单个无效路径 → 报错而不是 ok', 'error' in j8 and not j8.get('ok'), j8)
j9 = post('/api/play', {'root': CARD, 'rel': 'AlbumC/gone.wav'})
check('play 仍兼容旧的单个 rel 参数', 'error' in j9, j9)
j10 = post('/api/play', {'root': CARD,
                         'rels': ['AlbumC/gone.wav', '../../../outside.m3u']})
check('play 越界 / 非音频一律跳过', 'error' in j10 and not j10.get('ok'), j10)

# ---- v1.7.3：页②相对路径语义 / 设备前缀 / UTF-16 / 另存与重写边界 ----
from m3u import rewrite_one  # noqa: E402
from core import read_any  # noqa: E402

relp = put('Playlist/rel.m3u', b'..\\AlbumA\\01.wav\r\n..\\AlbumA\\02.wav\r\n')


def reset_rel():
    open(relp, 'wb').write(b'..\\AlbumA\\01.wav\r\n..\\AlbumA\\02.wav\r\n')


reset_rel()
r0 = rewrite_one(relp, CARD, 'relative', 'A:', '\\', 'utf-8', backup=False)
check('相对→相对：正确的相对路径保持不变', r0['changed'] == 0 and r0['written'] is False, r0)
reset_rel()
r1 = rewrite_one(relp, CARD, 'device', 'A:', '\\', 'utf-8', backup=False)
check('相对→设备：按 m3u 所在目录解析（不再多出 ..）',
      r1['after'] == ['A:\\AlbumA\\01.wav', 'A:\\AlbumA\\02.wav'], r1['after'])
reset_rel()
r2 = rewrite_one(relp, CARD, 'local', 'A:', '\\', 'utf-8', backup=False)
drv = os.path.splitdrive(CARD)[0]
check('相对→本机：同样按 m3u 所在目录解析',
      r2['after'] == [drv + '\\AlbumA\\01.wav', drv + '\\AlbumA\\02.wav'], r2['after'])
put('Playlist/local.flac')
here = put('Playlist/here.m3u', b'local.flac\r\n')
r3 = rewrite_one(here, CARD, 'device', 'A:', '\\', 'utf-8', backup=False)
check('同目录相对行不被当成卡根相对', r3['after'] == ['A:\\Playlist\\local.flac'], r3['after'])

devp = put('DevList.m3u', 'TF1:\\AlbumA\\01.wav\r\n/mnt/mmc/AlbumA/02.wav\r\n'.encode('utf-8'))
pd = parse_m3u(devp, CARD)
check('TF1: 与 /mnt/mmc 前缀被识别',
      [e['rel'] for e in pd['entries']] == ['AlbumA/01.wav', 'AlbumA/02.wav'], pd['entries'])
rd = rewrite_one(devp, CARD, 'device', 'A:', '\\', 'utf-8', backup=False)
check('设备前缀统一重写成 A:', rd['after'] == ['A:\\AlbumA\\01.wav', 'A:\\AlbumA\\02.wav'], rd['after'])

u16 = put('U16LE.m3u', 'A:\\AlbumA\\01.wav\r\n'.encode('utf-16'))
lines, enc = read_any(u16)
check('UTF-16LE（带 BOM）识别', enc == 'utf-16' and lines == ['A:\\AlbumA\\01.wav'], (enc, lines))
u16b = put('U16BE.m3u', b'\xfe\xff' + 'A:\\AlbumA\\01.wav\r\n'.encode('utf-16-be'))
check('UTF-16BE（带 BOM）识别', read_any(u16b)[0] == ['A:\\AlbumA\\01.wav'], read_any(u16b))
pu = parse_m3u(u16, CARD)
check('UTF-16 m3u 照常解析', pu['count'] == 1 and pu['entries'][0]['rel'] == 'AlbumA/01.wav', pu)

jn = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav'], 'out_dir': '',
                        'name': '..\\..\\pwned', 'mode': 'device'})
check('另存文件名带 .. 被拒', 'error' in jn, jn)
check('卡外没被写出文件',
      not os.path.exists(os.path.abspath(os.path.join(CARD, '..', '..', 'pwned.m3u'))))
jn2 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav'], 'out_dir': '',
                         'name': 'a/b', 'mode': 'device'})
check('另存文件名带分隔符被拒', 'error' in jn2, jn2)
jn3 = post('/api/save', {'root': CARD, 'rels': ['AlbumA/01.wav'],
                         'out_dir': '..\\..\\x', 'name': 'ok', 'mode': 'device'})
check('相对输出目录指向卡外被拒', 'error' in jn3, jn3)

out2 = os.path.join(BASE, 'outside2.m3u')
open(out2, 'w', encoding='utf-8', newline='').write('A:\\x.wav\r\n')
jr = post('/api/rewrite', {'paths': [out2], 'card_root': CARD, 'mode': 'device'})
check('重写卡外列表被拒', jr['results'][0].get('error'), jr)
check('卡外文件未被动', open(out2, encoding='utf-8', newline='').read() == 'A:\\x.wav\r\n')
jr2 = post('/api/rewrite', {'paths': [m3u_path], 'card_root': CARD,
                            'mode': 'device', 'dry_run': True})
check('卡内列表照常可重写', 'error' not in jr2['results'][0], jr2)

srv.shutdown()
try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留：目录', os.path.isdir(BASE), '| 缓存', os.path.exists(cache_file(CARD)))
sys.exit(0 if not fail else 1)
