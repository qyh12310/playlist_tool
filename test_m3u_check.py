# -*- coding: utf-8 -*-
"""全卡播放列表体检 + 批量换版本的回归：死链统计、候选排序（原版优先于 Live）、
各种路径写法（A:\\ / TF1: / 本机绝对 / 相对 / UTF-16）修复后保留原风格与换行、
备份、越界拒绝。自建假卡 + 独立端口 8796，跑完自动清理。"""
import json
import os
import shutil
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import save_cache  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_chktest')
CARD = os.path.join(BASE, 'card')
PORT = 8796
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def put(rel, data=b'x' * 64):
    full = os.path.join(CARD, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'wb').write(data)
    return full


def put_m3u(rel, text, encoding='utf-8', crlf=True):
    full = os.path.join(CARD, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    data = ('\r\n' if crlf else '\n').join(text) + ('\r\n' if crlf else '\n')
    with open(full, 'w', encoding=encoding, newline='') as f:
        f.write(data)
    return full


def post(path, body):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path),
                                 data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


shutil.rmtree(BASE, ignore_errors=True)
for r in ('Music/a.flac', 'Music/b.flac', 'Music/new.flac', 'Music/gone (Live).flac',
          'Other/c.flac'):
    put(r)
DRIVE = os.path.splitdrive(CARD)[0]          # 假卡所在盘符（本机绝对路径写法用）
put_m3u('Playlist/good.m3u', ['A:\\Music\\a.flac', 'A:\\Music\\b.flac'])
put_m3u('Playlist/bad.m3u', ['#EXTM3U', '# comment', 'A:\\Music\\gone.flac', 'A:\\Music\\b.flac'])
put_m3u('Playlist/rel.m3u', ['..\\Music\\gone2.flac', '..\\Music\\a.flac'], crlf=False)
put_m3u('Playlist/tf.m3u', ['TF1:/Music/gone.flac', 'TF1:/Music/a.flac'])
put_m3u('Playlist/local.m3u', [DRIVE + '\\Music\\gone.flac'])
put_m3u('Playlist/utf16.m3u', ['A:\\Music\\gone.flac'], encoding='utf-16')
OUT = os.path.join(BASE, 'outside.m3u')      # 卡外列表：不许体检修复
open(OUT, 'w', encoding='utf-8').write('A:\\Music\\gone.flac\n')

files = [
    {'rel': 'Music/a.flac', 'name': 'a.flac', 'dir': 'Music', 'ext': 'flac', 'size': 64, 'tag': {}},
    {'rel': 'Music/b.flac', 'name': 'b.flac', 'dir': 'Music', 'ext': 'flac', 'size': 64, 'tag': {}},
    # new.flac 的标签标题与死链 gone.flac 同名 → 应当成为第一候选
    {'rel': 'Music/new.flac', 'name': 'new.flac', 'dir': 'Music', 'ext': 'flac', 'size': 64,
     'tag': {'title': 'gone', 'artist': 'A'}},
    {'rel': 'Music/gone (Live).flac', 'name': 'gone (Live).flac', 'dir': 'Music', 'ext': 'flac',
     'size': 64, 'tag': {'title': 'gone (Live)', 'artist': 'A'}},
    {'rel': 'Other/c.flac', 'name': 'c.flac', 'dir': 'Other', 'ext': 'flac', 'size': 64, 'tag': {}},
]
save_cache(CARD, files)

srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

print('体检')
j = post('/api/m3u_check', {'root': CARD})
check('体检返回 ok', j.get('ok'), j.get('error'))
check('6 个列表全部体检', j.get('count') == 6, j.get('count'))
items = {x['name']: x for x in j['items']}
check('good.m3u 无死链', items['good.m3u']['missing'] == 0, items.get('good.m3u'))
check('bad.m3u 缺 1 可修 1', items['bad.m3u']['missing'] == 1 and items['bad.m3u']['fixable'] == 1,
      items.get('bad.m3u'))
check('rel.m3u 缺 1 无候选', items['rel.m3u']['missing'] == 1 and items['rel.m3u']['fixable'] == 0,
      items.get('rel.m3u'))
check('TF1: 前缀的死链也认', items['tf.m3u']['missing'] == 1 and items['tf.m3u']['fixable'] == 1,
      items.get('tf.m3u'))
check('本机绝对路径的死链也认', items['local.m3u']['missing'] == 1, items.get('local.m3u'))
check('UTF-16 列表能解析', items['utf16.m3u']['missing'] == 1
      and items['utf16.m3u']['encoding'] == 'utf-16', items.get('utf16.m3u'))
alts = items['bad.m3u']['missing_items'][0]['alts']
check('候选按 原版优先于 Live 排序', len(alts) >= 2 and alts[0]['rel'] == 'Music/new.flac'
      and alts[0]['why'] == '同名', alts)
check('汇总数字正确', j['missing'] == 5 and j['fixable'] == 4 and j['has_index'], j)
j2 = post('/api/m3u_check', {'root': CARD, 'paths': [OUT]})
check('卡外列表不进体检', j2['count'] == 0, j2)
NOCACHE = os.path.join(BASE, 'nocache')
put_m3u('../nocache/x.m3u', ['A:\\Music\\gone.flac'])
j3 = post('/api/m3u_check', {'root': NOCACHE})
check('无索引也能体检（只是没候选）', j3['count'] == 1 and j3['missing'] == 1
      and not j3['has_index'] and j3['items'][0]['fixable'] == 0, j3)

print('修复：保留原路径写法')
P = lambda n: os.path.join(CARD, 'Playlist', n)
j = post('/api/m3u_fix', {'root': CARD, 'backup': True, 'fixes': [
    {'path': P('bad.m3u'), 'changes': [{'from': 'Music/gone.flac', 'to': 'Music/new.flac'}]},
    {'path': P('tf.m3u'), 'changes': [{'from': 'Music/gone.flac', 'to': 'Music/new.flac'}]},
    {'path': P('local.m3u'), 'changes': [{'from': 'Music/gone.flac', 'to': 'Music/new.flac'}]},
    {'path': P('rel.m3u'), 'changes': [{'from': 'Music/gone2.flac', 'to': 'Music/a.flac'}]},
    {'path': P('utf16.m3u'), 'changes': [{'from': 'Music/gone.flac', 'to': 'Music/new.flac'}]},
]})
rs = {os.path.basename(r['path']): r for r in j['results']}
check('5 个列表全部写入', all(r.get('written') for r in rs.values()), rs)
raw = open(P('bad.m3u'), 'rb').read()
check('设备路径写法保留（A:\\ + CRLF + 注释不动）',
      raw == '#EXTM3U\r\n# comment\r\nA:\\Music\\new.flac\r\nA:\\Music\\b.flac\r\n'.encode('utf-8'), raw)
check('修复前自动备份 .bak', os.path.isfile(P('bad.m3u.bak'))
      and b'gone.flac' in open(P('bad.m3u.bak'), 'rb').read())
raw = open(P('tf.m3u'), 'rb').read()
check('TF1: 前缀与 / 分隔符保留', raw == 'TF1:/Music/new.flac\r\nTF1:/Music/a.flac\r\n'.encode('utf-8'), raw)
raw = open(P('local.m3u'), 'rb').read()
check('本机盘符写法保留', raw == (DRIVE + '\\Music\\new.flac\r\n').encode('utf-8'), raw)
raw = open(P('rel.m3u'), 'rb').read()
check('相对路径按 m3u 目录重建且 LF 换行保留',
      raw == b'..\\Music\\a.flac\n..\\Music\\a.flac\n', raw)
raw = open(P('utf16.m3u'), 'rb').read()
check('UTF-16 编码保留', raw[:2] in (b'\xff\xfe', b'\xfe\xff')
      and 'new.flac' in raw.decode('utf-16'), raw[:40])

print('修复：边界与拒绝')
j = post('/api/m3u_fix', {'root': CARD, 'fixes': [
    {'path': P('bad.m3u'), 'changes': [{'from': 'Music/b.flac', 'to': 'Music/nope.flac'}]}]})
r = j['results'][0]
check('新路径文件不存在 → 跳过不写', r.get('changed') == 0 and not r.get('written')
      and r['skipped'][0]['err'] == '新路径的文件不存在', r)
j = post('/api/m3u_fix', {'root': CARD, 'fixes': [
    {'path': P('bad.m3u'), 'changes': [{'from': 'Music/b.flac', 'to': '../outside.flac'}]}]})
check('.. 越界目标拒绝', j['results'][0]['skipped'][0]['err'].startswith('路径非法'), j)
j = post('/api/m3u_fix', {'root': CARD, 'fixes': [{'path': OUT, 'changes': [
    {'from': 'Music/gone.flac', 'to': 'Music/new.flac'}]}]})
check('卡外列表拒绝修复', j['results'][0].get('error') == '只能修复当前卡上的列表', j)
check('卡外文件未被动', open(OUT, encoding='utf-8').read() == 'A:\\Music\\gone.flac\n')
j = post('/api/m3u_fix', {'root': CARD, 'fixes': [{'path': P('bad.m3u'), 'changes': []}]})
check('空替换报错', 'error' in j['results'][0], j)
j = post('/api/m3u_check', {'root': CARD})
check('修复后再体检：死链 5 → 0', j['missing'] == 0 and j['fixable'] == 0, j)

srv.shutdown()
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
sys.exit(1 if fail else 0)