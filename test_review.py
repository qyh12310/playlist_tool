# -*- coding: utf-8 -*-
"""复核区功能测试：在工作区的 _revtest 造一张假卡，跑 移动/明细/恢复/彻底删除/越界 全链路。
不碰真卡。跑完自动清理。"""
import json
import os
import shutil
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')

from config import CACHE_DIR  # noqa: E402
from core import cache_file, load_cache, save_cache  # noqa: E402
from dupes import (find_duplicates, move_dupes, purge_dupes, restore_dupes,  # noqa: E402
                   review_stat, REVIEW_DIR, _manifest_path)

BASE = os.path.abspath('_revtest')
CARD = os.path.join(BASE, 'card')
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def wav(path, title, artist, album, dur, rate=8000):
    """真写满 data：块位置靠声明长度推进，短写会让后面的 LIST 定位错乱"""
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def info(k, v):
        b = v.encode('utf-8') + b'\x00'
        if len(b) % 2:
            b += b'\x00'
        return k + struct.pack('<I', len(b)) + b

    lst = b'INFO' + info(b'INAM', title) + info(b'IART', artist) + info(b'IPRD', album)
    if len(lst) % 2:
        lst += b'\x00'
    data = b'\x80' * (rate * dur)
    body = b'fmt ' + struct.pack('<I', 16) + struct.pack('<HHIIHH', 1, 1, rate, rate, 1, 8)
    body += b'LIST' + struct.pack('<I', len(lst)) + lst
    body += b'data' + struct.pack('<I', len(data)) + data
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WAVE' + body)


shutil.rmtree(BASE, ignore_errors=True)
wav(os.path.join(CARD, 'A', '01 Test Song.wav'), 'Test Song', 'Artist X', 'Album A', 60)
wav(os.path.join(CARD, 'B', '01 Test Song.wav'), 'Test Song', 'Artist X', 'Album A', 60)
wav(os.path.join(CARD, 'C', '01 Test Song (Instrumental).wav'), 'Test Song (Instrumental)',
    'Artist X', 'Album A', 60)
wav(os.path.join(CARD, 'D', 'Other.wav'), 'Other', 'Artist Y', 'Album D', 45)

from indexer import scan_audio  # noqa: E402
files, trunc = scan_audio(CARD)
save_cache(CARD, files)
print('假卡：%d 首  index=%s' % (len(files), cache_file(CARD)))
check('扫描到 4 首', len(files) == 4, len(files))

d = find_duplicates(CARD)
print('查重：%d 组（确认 %d / 版本 %d）' % (len(d['groups']), d['stat']['confirm'], d['stat']['version']))
check('查出重复组', len(d['groups']) >= 1, d['stat'])

# 1) 移动 → 明细里应带标签快照
g = d['groups'][0]
mv = g['items'][0]['rel'] if g['items'][0]['rel'] != g['keep'] else g['items'][1]['rel']
r = move_dupes(CARD, [mv])
check('移动 1 首', r['moved'] == [mv], r)
st = review_stat(CARD)
check('复核区计数 1', st['count'] == 1, st['count'])
check('明细带曲名快照', (st['items'][0]['tag'] or {}).get('title') == 'Test Song',
      st['items'][0]['tag'])
check('索引已移除该条', load_cache(CARD) and len(load_cache(CARD)['files']) == 3,
      len(load_cache(CARD)['files']))
man = json.load(open(_manifest_path(CARD), encoding='utf-8'))
check('清单里存了 tag', bool(man[0].get('tag')), man[0])

# 2) 老清单没 tag 时，明细应现场补读
man2 = [dict(m) for m in man]
for m in man2:
    m.pop('tag', None)
json.dump(man2, open(_manifest_path(CARD), 'w', encoding='utf-8'), ensure_ascii=False)
st = review_stat(CARD)
check('旧清单无 tag → 现场补读', (st['items'][0]['tag'] or {}).get('artist') == 'Artist X',
      st['items'][0]['tag'])
check('补读后回写清单', bool(json.load(open(_manifest_path(CARD), encoding='utf-8'))[0].get('tag')))

# 3) 恢复勾选
dest = st['items'][0]['dest']
r = restore_dupes(CARD, [dest])
check('恢复 1 首', r['restored'] == [mv], r)
check('恢复后索引回填到 4', len(load_cache(CARD)['files']) == 4, len(load_cache(CARD)['files']))
check('复核区清空', review_stat(CARD)['count'] == 0)
check('复核区目录被清掉', not os.path.isdir(os.path.join(CARD, REVIEW_DIR)))

# 4) 再移一次，彻底删除
r = move_dupes(CARD, [mv])
dest = review_stat(CARD)['items'][0]['dest']
p = purge_dupes(CARD, [dest])
check('删除 1 首', p['purged'] == [dest], p)
check('文件真的没了', not os.path.exists(os.path.join(CARD, mv.replace('/', os.sep))))
check('索引仍 3 首', len(load_cache(CARD)['files']) == 3, len(load_cache(CARD)['files']))
check('复核区清空且目录消失', review_stat(CARD)['count'] == 0
      and not os.path.isdir(os.path.join(CARD, REVIEW_DIR)))

# 5) 手工拖进复核区（不经 move，索引里还在）→ 删除要同步索引
manual_src = os.path.join(CARD, 'D', 'Other.wav')
manual_dst = os.path.join(CARD, REVIEW_DIR, 'manual', 'Other.wav')
os.makedirs(os.path.dirname(manual_dst), exist_ok=True)
shutil.move(manual_src, manual_dst)
check('手工拖动前索引还是 3 首', len(load_cache(CARD)['files']) == 3)
st = review_stat(CARD)
check('手工文件也能列出', st['count'] == 1, st)
check('手工文件标签现场读出', (st['items'][0]['tag'] or {}).get('title') == 'Other',
      st['items'][0]['tag'])
p = purge_dupes(CARD, [st['items'][0]['dest']])
check('删除手工文件', p['purged'] and len(p['purged']) == 1, p)
check('索引同步减到 2 首', len(load_cache(CARD)['files']) == 2,
      len(load_cache(CARD)['files']))

# 6) 越界与非法目标
open(os.path.join(CARD, 'evil.wav'), 'wb').write(b'x')
bad = purge_dupes(CARD, ['../evil.wav', '_dupes_review/../../evil.wav',
                         os.path.join(REVIEW_DIR, 'nope.wav')])
check('越界路径被拒', len(bad['purged']) == 0 and len(bad['errors']) == 3, bad)
check('evil.wav 仍在', os.path.exists(os.path.join(CARD, 'evil.wav')))

# 7) v1.7.3：移动/恢复的路径边界（.. 与非法 dest 一律拒绝）
outside = os.path.join(BASE, 'outside.wav')
wav(outside, 'Outside', 'Z', 'Z', 5)
r = move_dupes(CARD, ['../outside.wav'])
check('move 的 .. rel 被拒', not r['moved'] and r['errors'], r)
check('卡外文件未被搬动', os.path.isfile(outside))
r = move_dupes(CARD, ['B/01 Test Song.wav'], dest='../evil')
check('move 的 .. dest 被拒', not r['moved'] and r['errors'], r)
r = move_dupes(CARD, ['B/01 Test Song.wav'], dest='elsewhere')
check('move 的非复核区 dest 被拒', not r['moved'] and r['errors'], r)
check('源文件未被动', os.path.isfile(os.path.join(CARD, 'B', '01 Test Song.wav')))
r = restore_dupes(CARD, ['../outside.wav'])
check('restore 的越界 dest 被拒', not r['restored'] and r['conflicts'], r)
check('卡外文件仍在', os.path.isfile(outside))

# 清理
try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留目录：', os.path.isdir(BASE), '| 残留缓存：', os.path.exists(cache_file(CARD)))
print('cache 目录现存：', sorted(os.listdir(CACHE_DIR))[-3:] if os.path.isdir(CACHE_DIR) else '-')
sys.exit(0 if not fail else 1)
