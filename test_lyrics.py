# -*- coding: utf-8 -*-
"""歌词功能的回归：本地匹配（同目录 / LRC 子目录 / 根目录）、保存 / 移动 / 读取，
在线接口的 JSON 解析（_http 打桩，不联网），以及 HTTP 路由。跑完自动清理。"""
import json
import os
import shutil
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lyrics as L  # noqa: E402
from core import save_cache  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_lyrtest')
CARD = os.path.join(BASE, 'card')
PORT = 8793
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def put(rel, data=b''):
    full = os.path.join(CARD, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'wb').write(data)
    return full


def post(path, body):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path),
                                 data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


shutil.rmtree(BASE, ignore_errors=True)
AUDIO = ['AlbumA/01 - foo.flac', 'AlbumA/02 - bar.flac', 'AlbumA/03 - baz.flac',
         'AlbumB/01.wav', 'AlbumB/02.wav', 'AlbumC/x.flac', 'AlbumD/y.flac']
for r in AUDIO:
    put(r, b'fLaC' + b'\x00' * 30)
put('AlbumA/01 - foo.lrc', b'[00:01.00]foo')
put('AlbumA/Lrc/02 - bar.lrc', b'[00:01.00]bar')            # 文件夹大小写混写
put('AlbumA/03 - baz.flac.lrc', b'[00:01.00]baz')           # 带音频扩展名：不再认，应成 orphan
put('AlbumC/x.LRC', b'[00:01.00]x')                          # 扩展名大写
put('AlbumD/y.lrc', b'[00:01.00]y')
put('.downpic/01.lrc', b'[00:01.00]one')                     # 根歌词目录
put('.downpic/orphan.lrc', b'[00:01.00]nobody')             # 对不上任何歌
put('.downpic/01 - foo.lrc', b'[00:01.00]foo dup')          # 同曲另有根目录一份（应优先同目录）
files = []
for r in AUDIO:
    files.append({'rel': r, 'dir': r.rsplit('/', 1)[0] if '/' in r else '',
                  'name': r.rsplit('/', 1)[-1], 'ext': '.' + r.rsplit('.', 1)[-1].lower(),
                  'size': 34, 'tag': {'title': r.rsplit('/', 1)[-1].rsplit('.', 1)[0]}})

print('匹配')
s = L.scan(CARD, files)
check('自动猜出根歌词目录 .downpic', s['lyric_dir'] == '.downpic', s['lyric_dir'])
check('目录存在标记', s['lyric_dir_exists'] is True, s)
m = s['matched']
check('同目录同名 → same', m['AlbumA/01 - foo.flac'] == {'k': 'same', 'p': 'AlbumA/01 - foo.lrc'}, m.get('AlbumA/01 - foo.flac'))
check('同目录 Lrc 子文件夹（大小写不敏感）→ lrc', m['AlbumA/02 - bar.flac']['k'] == 'lrc'
      and m['AlbumA/02 - bar.flac']['p'] == 'AlbumA/Lrc/02 - bar.lrc', m.get('AlbumA/02 - bar.flac'))
check('带音频扩展名的 .flac.lrc 不再匹配', 'AlbumA/03 - baz.flac' not in m, m.get('AlbumA/03 - baz.flac'))
check('根歌词目录（.downpic）→ root', m['AlbumB/01.wav'] == {'k': 'root', 'p': '.downpic/01.lrc'}, m.get('AlbumB/01.wav'))
check('没歌词的歌不在 matched 里', 'AlbumB/02.wav' not in m)
check('.LRC 大写扩展名也认', m['AlbumC/x.flac'] == {'k': 'same', 'p': 'AlbumC/x.LRC'}, m.get('AlbumC/x.flac'))
check('同目录优先于根目录（同名曲子两份歌词时）', m['AlbumD/y.flac'] == {'k': 'same', 'p': 'AlbumD/y.lrc'}, m.get('AlbumD/y.flac'))
orp = {o['p'] for o in s['orphans']}
check('闲置歌词进 orphans（orphan.lrc、带拓展名的 baz.flac.lrc 与被同目录压住的 .downpic/01 - foo.lrc）',
      orp == {'.downpic/orphan.lrc', 'AlbumA/03 - baz.flac.lrc', '.downpic/01 - foo.lrc'}, orp)
check('三种来源计数', s['kinds'] == {'same': 3, 'lrc': 1, 'root': 1}, s['kinds'])
check('歌词文件总数 8', s['lyric_count'] == 8, s['lyric_count'])

s2 = L.scan(CARD, files, lyric_dir='Lyrics')
check('指定不存在的根目录时 root 不再命中', 'AlbumB/01.wav' not in s2['matched'] and s2['lyric_dir_exists'] is False, s2['kinds'])

print('保存')
j = L.save(CARD, 'AlbumB/LRC/02.wav.lrc', '[00:01.00]saved\r\n[00:02.00]line2\r\n')
check('写新歌词（顺带建 LRC 目录）', j.get('ok') and os.path.isfile(os.path.join(CARD, 'AlbumB', 'LRC', '02.wav.lrc')), j)
raw = open(os.path.join(CARD, 'AlbumB', 'LRC', '02.wav.lrc'), 'rb').read()
check('正文按 UTF-8 原样写入（CRLF 保留）', raw == '[00:01.00]saved\r\n[00:02.00]line2\r\n'.encode('utf-8'), raw)
j = L.save(CARD, 'AlbumB/LRC/02.wav.lrc', 'x')
check('已存在时返回 conflict 不覆盖', j.get('conflict') is True and not j.get('ok'), j)
check('原内容没变', open(os.path.join(CARD, 'AlbumB', 'LRC', '02.wav.lrc'), 'rb').read().startswith(b'[00:01.00]saved'))
j = L.save(CARD, 'AlbumB/LRC/02.wav.lrc', 'x', overwrite=True)
check('overwrite=True 才覆盖', j.get('ok') and open(os.path.join(CARD, 'AlbumB', 'LRC', '02.wav.lrc'), encoding='utf-8').read() == 'x', j)
j = L.save(CARD, 'AlbumB/02.txt', 'x')
check('非 .lrc 拒绝', 'error' in j and not j.get('ok'), j)
os.remove(os.path.join(CARD, 'AlbumB', 'LRC', '02.wav.lrc'))   # 别影响后面「AlbumB/02 一开始没歌词」的前提
j = L.save(CARD, '../outside.lrc', 'x')
check('.. 越界拒绝', 'error' in j and not os.path.exists(os.path.join(BASE, 'outside.lrc')), j)
j = L.save(CARD, 'D:/tmp/x.lrc', 'x')
check('带盘符的绝对路径拒绝', 'error' in j, j)

print('移动 / 改名')
j = L.move(CARD, 'AlbumA/01 - foo.lrc', 'AlbumA/01 - foo (改名).lrc')
check('同目录改名', j.get('ok') and os.path.isfile(os.path.join(CARD, 'AlbumA', '01 - foo (改名).lrc'))
      and not os.path.exists(os.path.join(CARD, 'AlbumA', '01 - foo.lrc')), j)
j = L.move(CARD, 'AlbumA/01 - foo (改名).lrc', '.downpic/foo.lrc')
check('跨目录移动（同盘 rename）', j.get('ok') and os.path.isfile(os.path.join(CARD, '.downpic', 'foo.lrc')), j)
j = L.move(CARD, '.downpic/foo.lrc', '.downpic/01.lrc')
check('目标已存在 → conflict', j.get('conflict') is True, j)
check('冲突时源文件还在', os.path.isfile(os.path.join(CARD, '.downpic', 'foo.lrc')))
j = L.move(CARD, '.downpic/foo.lrc', '.downpic/01.lrc', overwrite=True)
check('overwrite=True 覆盖', j.get('ok'), j)
j = L.move(CARD, '.downpic/nope.lrc', 'AlbumA/x.lrc')
check('源不存在报错', 'error' in j, j)
j = L.move(CARD, 'AlbumA/x.LRC', 'AlbumA/x.txt')
check('目标扩展名不是 .lrc 拒绝', 'error' in j, j)
j = L.move(CARD, 'AlbumA/x.LRC', 'AlbumA/../x.LRC')
check('.. 越界拒绝', 'error' in j, j)
r = L.read(CARD, 'AlbumA/03 - baz.flac.lrc')
check('读取歌词正文', r.get('ok') and r['text'] == '[00:01.00]baz', r)
check('读不存在的文件报错', 'error' in L.read(CARD, 'nope.lrc'))

print('在线接口解析（_http 打桩）')
_orig = L._http
seen = {}


def fake_http(url, data=None, headers=None, timeout=15):
    seen['url'] = url
    if 'search/song' in url:
        return json.dumps({'data': {'info': [
            {'hash': 'ABC123', 'songname': '夜に駆ける', 'singername': 'YOASOBI',
             'album_name': 'THE BOOK', 'duration': 261},
            {'hash': '', 'songname': '无 hash'}]}}).encode()
    if url.startswith('http://m.kugou.com/app/i/krc.php'):
        return b'\xef\xbb\xbf[ti:t]\r\n[00:01.00]hi\r\n'
    if 'search/pc' in url:
        assert b'type=1' in (data or b'')
        return json.dumps({'result': {'songs': [
            {'id': 123, 'name': '夜に駆ける', 'artists': [{'name': 'A'}, {'name': 'B'}],
             'album': {'name': 'AL'}, 'duration': 261000}]}}).encode()
    if 'song/media' in url:
        if 'id=222' in url:
            return json.dumps({'lyric': '', 'nolyric': True}).encode()
        return json.dumps({'lyric': '[00:01.00]163\n'}).encode()
    raise AssertionError('unexpected url ' + url)


L._http = fake_http
ks = L.search_kugou('夜に駆ける')
check('酷狗搜索解析（过滤空 hash）', len(ks) == 1 and ks[0]['id'] == 'ABC123'
      and ks[0]['title'] == '夜に駆ける' and ks[0]['artist'] == 'YOASOBI'
      and ks[0]['album'] == 'THE BOOK' and ks[0]['dur'] == 261 and ks[0]['src'] == 'kugou', ks)
check('酷狗搜索 URL 带关键词与 pagesize', 'keyword=' in seen['url'] and 'pagesize=8' in seen['url'], seen['url'])
n1 = L.search_163('夜に駆ける')
check('网易搜索解析（多歌手用 / 连、时长转秒）', len(n1) == 1 and n1[0]['id'] == '123'
      and n1[0]['artist'] == 'A/B' and n1[0]['album'] == 'AL' and n1[0]['dur'] == 261
      and n1[0]['src'] == '163', n1)
f = L.fetch('kugou', 'ABC123', 261)
check('酷狗取词：LRC 文本保留 BOM 与 CRLF', f.get('ok') and f['text'] == '\ufeff[ti:t]\r\n[00:01.00]hi\r\n', repr(f.get('text', ''))[:60])
check('酷狗取词带上 timelength(ms)', 'timelength=261000' in seen['url'], seen['url'])
f = L.fetch('163', '123')
check('网易取词', f.get('ok') and '[00:01.00]163' in f['text'], f)
f = L.fetch('163', '222')
check('网易没歌词时返回 error', 'error' in f, f)


def fake_alt(url, data=None, headers=None, timeout=15):
    if 'hash=PRIMARY' in url:
        return b''
    if 'hash=ALT1' in url:
        return b'\xef\xbb\xbf[00:01.00]alt\r\n'
    raise AssertionError('unexpected url ' + url)


L._http = fake_alt
f = L.fetch('kugou', 'PRIMARY', 100, ['ALT1'])
check('酷狗主 hash 取不到时回退 320/sq hash', f.get('ok') and 'alt' in f.get('text', ''), f)
L._http = fake_http


def fake_bad(url, data=None, headers=None, timeout=15):
    if 'krc.php' in url:
        return b'{"errcode":1}'
    raise OSError('network down')


L._http = fake_bad
f = L.fetch('kugou', 'ABC123', 1)
check('酷狗返回非 LRC 时返回 error', 'error' in f, f)
sr = L.search('x')                      # 两个源都挂 → 不抛异常，errors 有记录
check('两个来源都失败时 search 仍返回结构', sr.get('ok') and sr['items'] == [] and len(sr['errors']) == 2, sr)
L._http = _orig

print('HTTP 路由')
save_cache(CARD, files)
srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
j = post('/api/lyrics_scan', {'root': CARD})
check('/api/lyrics_scan 返回匹配', j.get('ok') and len(j['matched']) == 5, (j.get('error'), len(j.get('matched') or {})))
check('/api/lyrics_scan 带 orphans', len(j.get('orphans') or []) >= 1, j.get('orphans'))
j = post('/api/lyric_save', {'root': CARD, 'path': 'AlbumB/02.lrc', 'text': '[00:01.00]b2'})
check('/api/lyric_save 写入', j.get('ok'), j)
j = post('/api/lyrics_scan', {'root': CARD})
check('保存后再扫，AlbumB/02.wav 变成同目录命中',
      j['matched'].get('AlbumB/02.wav') == {'k': 'same', 'p': 'AlbumB/02.lrc'}, j['matched'].get('AlbumB/02.wav'))
j = post('/api/lyric_move', {'root': CARD, 'from': 'AlbumB/02.lrc', 'to': '.downpic/02.lrc'})
check('/api/lyric_move 移动', j.get('ok') and j.get('to') == '.downpic/02.lrc', j)
j = post('/api/lyrics_scan', {'root': CARD})
check('移走后变成根目录命中', j['matched'].get('AlbumB/02.wav', {}).get('k') == 'root', j['matched'].get('AlbumB/02.wav'))
j = post('/api/lyric_read', {'root': CARD, 'path': '.downpic/02.lrc'})
check('/api/lyric_read 读取', j.get('ok') and j['text'] == '[00:01.00]b2', j)
j = post('/api/lyric_save', {'root': CARD, 'path': '../evil.lrc', 'text': 'x'})
check('接口层越界写拒绝', 'error' in j, j)

srv.shutdown()
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
sys.exit(1 if fail else 0)
