# -*- coding: utf-8 -*-
"""批量补齐缺词的回归：三档判定（有把握/存疑/无结果）、伴奏跳过、限速任务、
预览/正文接口、批量保存（same/lrc/root、冲突跳过、覆盖）。在线接口 _http 打桩，
不联网。独立端口 8795 + 自建假卡，跑完自动清理。"""
import json
import os
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lyrics as L  # noqa: E402
from core import save_cache  # noqa: E402
from server import Handler  # noqa: E402

BASE = os.path.abspath('_lybtest')
CARD = os.path.join(BASE, 'card')
PORT = 8795
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def put(rel, data=b'fLaC' + b'\x00' * 30):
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
AUDIO = [
    ('AlbumA/01. 夜曲.flac', '夜曲', '周杰伦', 227),        # 精确命中 → ok
    ('AlbumA/02. 晴天.flac', '晴天', '周杰伦', 269),        # 歌手不一致 → suspect
    ('AlbumA/03. 发如雪.flac', '发如雪', '周杰伦', 299),    # 已有歌词 → 不进队列
    ('AlbumA/04. 星 (Instrumental).flac', '星 (Instrumental)', 'B', 200),  # 伴奏 → 跳过
    ('AlbumB/01. 未知曲.flac', '未知曲', 'X', 200),         # 搜不到 → none
    ('AlbumB/02. 坏歌.flac', '坏歌', 'Y', 100),             # 取词失败 → error
    ('AlbumB/03. 时长差.flac', '时长差', 'Z', 100),         # 时长差 100s → suspect
]
files = []
for rel, title, artist, dur in AUDIO:
    put(rel)
    files.append({'rel': rel, 'dir': rel.rsplit('/', 1)[0], 'name': rel.rsplit('/', 1)[-1],
                  'ext': '.flac', 'size': 34,
                  'tag': {'title': title, 'artist': artist, 'dur': dur}})
put('AlbumA/03. 发如雪.lrc', b'[00:01.00]keep')
save_cache(CARD, files)

# ---- 在线源打桩：按搜索词分发 ----
_orig = L._http


def fake_http(url, data=None, headers=None, timeout=15):
    if 'search/song' in url:
        kw = urllib.parse.unquote(url.split('keyword=')[1].split('&')[0])
        table = {
            '夜曲': [{'hash': 'H1', 'songname': '夜曲', 'singername': '周杰伦', 'duration': 227}],
            '晴天': [{'hash': 'H2', 'songname': '晴天', 'singername': '别的歌手', 'duration': 269}],
            '坏歌': [{'hash': 'H3', 'songname': '坏歌', 'singername': 'Y', 'duration': 100}],
            '时长差': [{'hash': 'H4', 'songname': '时长差', 'singername': 'Z', 'duration': 200}],
        }
        info = next((v for k, v in table.items() if k in kw), [])
        return json.dumps({'data': {'info': info}}).encode()
    if 'search/pc' in url:
        return json.dumps({'result': {'songs': []}}).encode()
    if 'krc.php' in url:
        if 'hash=H3' in url:
            return b'{"errcode":1}'                     # 非 LRC → 取词失败
        return b'\xef\xbb\xbf[00:01.00]la\r\n[00:02.00]la\r\n'
    raise AssertionError('unexpected url ' + url)


L._http = fake_http

srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

print('批量任务：三档判定')
j = post('/api/lyric_batch_start', {'root': CARD, 'where': 'same', 'delay': 0})
check('启动返回 job id', j.get('job'), j)
jid = j['job']
st = {}
for _ in range(100):
    st = post('/api/lyric_batch_status', {'id': jid})
    if st.get('phase') in ('done', 'cancelled', 'error'):
        break
    time.sleep(0.05)
check('任务完成', st.get('phase') == 'done', st)
check('队列 = 缺词 5 首（已有歌词/伴奏不进）', st.get('total') == 5, st)
check('伴奏跳过计数 1', st.get('skipped_instr') == 1, st)
r = post('/api/lyric_batch_result', {'id': jid})
items = {x['rel']: x for x in r.get('items') or []}
check('结果 5 条', len(items) == 5, list(items))
check('夜曲 → ok（歌名/歌手/时长全对）', items['AlbumA/01. 夜曲.flac']['status'] == 'ok',
      items.get('AlbumA/01. 夜曲.flac'))
check('晴天 → suspect（歌手不一致）', items['AlbumA/02. 晴天.flac']['status'] == 'suspect'
      and '歌手不一致' in items['AlbumA/02. 晴天.flac']['why'], items.get('AlbumA/02. 晴天.flac'))
check('时长差 → suspect（时长差 100s）', items['AlbumB/03. 时长差.flac']['status'] == 'suspect'
      and '时长差 100s' in items['AlbumB/03. 时长差.flac']['why'], items.get('AlbumB/03. 时长差.flac'))
check('未知曲 → none', items['AlbumB/01. 未知曲.flac']['status'] == 'none',
      items.get('AlbumB/01. 未知曲.flac'))
check('坏歌 → error（取词失败但保留候选）', items['AlbumB/02. 坏歌.flac']['status'] == 'error'
      and items['AlbumB/02. 坏歌.flac']['cand'], items.get('AlbumB/02. 坏歌.flac'))
check('ok/suspect 带正文与预览', items['AlbumA/01. 夜曲.flac']['chars'] > 0
      and items['AlbumA/01. 夜曲.flac']['preview'].startswith('[00:01.00]'), items.get('AlbumA/01. 夜曲.flac'))
check('结果列表不带全文（只有 preview/chars）', 'text' not in items['AlbumA/01. 夜曲.flac'])
check('目标路径按 same 计算', items['AlbumA/01. 夜曲.flac']['to'] == 'AlbumA/01. 夜曲.lrc',
      items['AlbumA/01. 夜曲.flac'].get('to'))
t = post('/api/lyric_batch_text', {'id': jid, 'rel': 'AlbumA/01. 夜曲.flac'})
check('正文接口取全文（BOM/CRLF 保留）', t.get('ok') and t['text'].startswith('\ufeff[00:01.00]'), t)
check('正文接口：无结果的条目报错', 'error' in post('/api/lyric_batch_text', {'id': jid, 'rel': 'AlbumB/01. 未知曲.flac'}))

print('批量保存')
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumA/01. 夜曲.flac', 'AlbumA/02. 晴天.flac'],
                                    'where': 'same'})
check('保存 2 条（ok + 存疑都可选）', j.get('ok') and len(j['saved']) == 2 and not j['errors'], j)
check('歌词落到同目录同名', os.path.isfile(os.path.join(CARD, 'AlbumA', '01. 夜曲.lrc'))
      and os.path.isfile(os.path.join(CARD, 'AlbumA', '02. 晴天.lrc')))
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumA/01. 夜曲.flac'], 'where': 'same'})
check('重复保存默认跳过（目标已存在）', len(j['saved']) == 0 and len(j['skipped']) == 1, j)
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumA/01. 夜曲.flac'], 'where': 'same',
                                    'overwrite': True})
check('overwrite=True 才覆盖', len(j['saved']) == 1, j)
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumB/03. 时长差.flac'], 'where': 'root',
                                    'lyric_dir': '.downpic'})
check('存到根歌词目录（用音频文件名）', len(j['saved']) == 1
      and os.path.isfile(os.path.join(CARD, '.downpic', '03. 时长差.lrc')), j)
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumB/03. 时长差.flac'], 'where': 'lrc'})
check('存到 LRC 子目录', len(j['saved']) == 1
      and os.path.isfile(os.path.join(CARD, 'AlbumB', 'LRC', '03. 时长差.lrc')), j)
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': ['AlbumB/01. 未知曲.flac'], 'where': 'same'})
check('无正文的条目跳过不报错', len(j['saved']) == 0 and j['skipped'][0]['why'] == '没有歌词正文', j)
j = post('/api/lyric_batch_apply', {'id': jid, 'rels': []})
check('空勾选报错', 'error' in j, j)
s = L.scan(CARD, files)
check('保存后再扫：有词 1 → 4，已有歌词未被覆盖', len(s['matched']) == 4
      and open(os.path.join(CARD, 'AlbumA', '03. 发如雪.lrc'), encoding='utf-8').read() == '[00:01.00]keep',
      len(s['matched']))

print('指定 rels / 取消 / 无索引')
j = post('/api/lyric_batch_start', {'root': CARD, 'rels': ['AlbumA/04. 星 (Instrumental).flac',
                                                          'AlbumB/01. 未知曲.flac'], 'delay': 0})
jid2 = j['job']
for _ in range(100):
    st = post('/api/lyric_batch_status', {'id': jid2})
    if st.get('phase') in ('done', 'cancelled', 'error'):
        break
    time.sleep(0.05)
check('显式 rels 也跳过伴奏、只处理缺词', st.get('total') == 1, st)
j = post('/api/lyric_batch_start', {'root': CARD, 'delay': 0.4})
jid3 = j['job']
time.sleep(0.1)
post('/api/scan_cancel', {'id': jid3})
for _ in range(100):
    st = post('/api/lyric_batch_status', {'id': jid3})
    if st.get('phase') in ('done', 'cancelled', 'error'):
        break
    time.sleep(0.05)
check('取消后 phase=cancelled 且保留部分结果', st.get('phase') == 'cancelled'
      and st.get('done') <= st.get('total'), st)
EMPTY = os.path.join(BASE, 'empty')
os.makedirs(EMPTY)
check('无索引启动报错', 'error' in post('/api/lyric_batch_start', {'root': EMPTY}))
check('不存在的任务报错', 'error' in post('/api/lyric_batch_status', {'id': 'nope'}))

L._http = _orig
srv.shutdown()
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
sys.exit(1 if fail else 0)