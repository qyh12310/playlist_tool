# -*- coding: utf-8 -*-
"""空文件夹清理的全链路测试：在工作区造假卡，跑 查找/分类/移动/连锁清父目录/恢复/删除/越界。
不碰真卡，跑完自动清理。"""
import os
import shutil
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')

from cleanup import (TRASH_DIR, find_empty_dirs, move_dirs, purge_dirs,  # noqa: E402
                     restore_dirs, trash_stat)
from core import cache_file, save_cache  # noqa: E402
from indexer import scan_audio  # noqa: E402

BASE = os.path.abspath('_cleantest')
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


def wav(path, title, dur=10, rate=8000):
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def info(k, v):
        b = v.encode('utf-8') + b'\x00'
        return k + struct.pack('<I', len(b)) + (b if len(b) % 2 == 0 else b + b'\x00')

    lst = b'INFO' + info(b'INAM', title)
    if len(lst) % 2:
        lst += b'\x00'
    data = b'\x80' * (rate * dur)
    body = b'fmt ' + struct.pack('<I', 16) + struct.pack('<HHIIHH', 1, 1, rate, rate, 1, 8)
    body += b'LIST' + struct.pack('<I', len(lst)) + lst
    body += b'data' + struct.pack('<I', len(data)) + data
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WAVE' + body)


def put(path, data=b'x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


shutil.rmtree(BASE, ignore_errors=True)
# 有音乐的目录：不列
wav(os.path.join(CARD, '专辑A', '01 song.wav'), 'Song')
put(os.path.join(CARD, '专辑A', 'cover.jpg'))
wav(os.path.join(CARD, '有音乐的', 'track.wav'), 'Track')
# 只剩封面/文档：media
put(os.path.join(CARD, '专辑B', 'cover.jpg'))
put(os.path.join(CARD, '专辑B', 'bk', '02.jpg'))
put(os.path.join(CARD, '专辑B', '论坛.url'))
put(os.path.join(CARD, '专辑B', '说明.txt'))
# 空目录（父目录也空，只应列最外层）
os.makedirs(os.path.join(CARD, '专辑C', 'sub', 'deep'))
# 真空目录
os.makedirs(os.path.join(CARD, '空壳'))
# 含其它文件：other
put(os.path.join(CARD, '混装', 'cover.jpg'))
put(os.path.join(CARD, '混装', 'bk.zip'), b'x' * 2048)
# 只有视频的目录：.mp4 在 AUDIO_EXTS 里，应当当作「有内容」不列（宁漏不误）
put(os.path.join(CARD, '只有视频', 'live.mp4'), b'x' * 2048)
# v1.7.3：固件白名单补齐的格式（.dts/.mp2/.ac3/.iso）也算「有内容」
put(os.path.join(CARD, 'DTS专辑', 't.dts'), b'x' * 64)
put(os.path.join(CARD, 'MP2专辑', 't.mp2'), b'x' * 64)
put(os.path.join(CARD, 'AC3专辑', 't.ac3'), b'x' * 64)
put(os.path.join(CARD, 'ISO专辑', 't.iso'), b'x' * 64)
# AppleDouble 垃圾不算内容：只有 ._ 文件的目录应当被列为真空
put(os.path.join(CARD, '只有垃圾', '._fake.flac'), b'x' * 64)
put(os.path.join(CARD, '只有垃圾', '._fake.lrc'), b'x' * 64)
# 系统目录整个跳过：不扫描也不列为候选
put(os.path.join(CARD, 'lost+found', 'x.wav'), b'x' * 64)
put(os.path.join(CARD, 'Android', 'data', 'com.x', 'y.wav'), b'x' * 64)
# 连锁：Z 里只有空的 w，移动 w 后 Z 应变空
os.makedirs(os.path.join(CARD, 'Z', 'w'))
# 不该被列：回收区、查重复核区
put(os.path.join(CARD, '_m3utest', 'old', 'cover.jpg'))
put(os.path.join(CARD, '_dupes_review', 'x', 'cover.jpg'))
# 歌词 / 播放列表目录：默认排除（名字命中 与 内容全是 .lrc 两条路都测）
put(os.path.join(CARD, 'Lyrics', '01 song.lrc'))
put(os.path.join(CARD, 'Lyrics', 'cover.jpg'))
put(os.path.join(CARD, '专辑D', '备份', 'x.lrc'))        # 名字不带 lyric，但整棵子树只有歌词
put(os.path.join(CARD, 'Playlist', 'Playlist1.m3u'))
put(os.path.join(CARD, '歌单', 'a.pls'))

files, _ = scan_audio(CARD)
save_cache(CARD, files)
print('假卡：%d 首音频' % len(files))

r = find_empty_dirs(CARD)
rels = [i['rel'] for i in r['items']]
print('候选：', rels)
print('统计：', r['stat'])
check('有音乐的目录不列', '专辑A' not in rels and '有音乐的' not in rels, rels)
check('只剩封面文档的被列出', '专辑B' in rels, rels)
check('只列最外层（不列 专辑C/sub）', '专辑C' in rels and not any(x.startswith('专辑C/') for x in rels), rels)
check('真空目录被列出', '空壳' in rels, rels)
check('只有视频的目录不列', '只有视频' not in rels, rels)
check('固件白名单新格式算内容（dts/mp2/ac3/iso）',
      not any(x in rels for x in ('DTS专辑', 'MP2专辑', 'AC3专辑', 'ISO专辑')), rels)
check('lost+found / Android 不列为候选',
      'lost+found' not in rels and 'Android' not in rels, rels)
check('AppleDouble 不被索引成音频', not any(f['name'].startswith('._') for f in files),
      [f['rel'] for f in files if f['name'].startswith('._')])
check('lost+found / Android 不被扫描',
      not any(f['rel'].startswith(('lost+found/', 'Android/')) for f in files))
check('新格式被扫描进索引',
      sum(1 for f in files if f['ext'] in ('dts', 'mp2', 'ac3', 'iso')) == 4,
      [f['rel'] for f in files])
check('回收区/测试区/复核区被跳过',
      not any(x.startswith((TRASH_DIR, '_m3utest', '_dupes_review')) for x in rels), rels)
by = {i['rel']: i for i in r['items']}
check('分类 media', by.get('专辑B', {}).get('cls') == 'media', by.get('专辑B'))
check('分类 empty', by.get('专辑C', {}).get('cls') == 'empty', by.get('专辑C'))
check('分类 other', by.get('混装', {}).get('cls') == 'other', by.get('混装'))
check('只有 AppleDouble 垃圾的目录列为真空',
      by.get('只有垃圾', {}).get('cls') == 'empty', by.get('只有垃圾'))
check('描述写清剩什么', '图片' in by.get('专辑B', {}).get('desc', ''), by.get('专辑B'))

# 歌词 / 播放列表目录：默认排除
check('歌词目录默认不列（名字命中 / 内容全是 lrc）',
      'Lyrics' not in rels and '专辑D' not in rels, rels)
check('播放列表目录默认不列（Playlist / 歌单）',
      'Playlist' not in rels and '歌单' not in rels, rels)
check('统计里写明排除了几个',
      r['stat']['skipped_lyrics'] == 2 and r['stat']['skipped_playlists'] == 2, r['stat'])
r_all = find_empty_dirs(CARD, {'keep_lyrics': False, 'keep_playlists': False})
rels_all = [i['rel'] for i in r_all['items']]
by_all = {i['rel']: i for i in r_all['items']}
check('关掉开关后四个都出现',
      all(x in rels_all for x in ('Lyrics', '专辑D', 'Playlist', '歌单')), rels_all)
check('歌词目录归类为「只剩文档」', by_all.get('Lyrics', {}).get('cls') == 'media', by_all.get('Lyrics'))
check('kind 标注正确', by_all.get('Lyrics', {}).get('kind') == 'lyrics'
      and by_all.get('Playlist', {}).get('kind') == 'playlist', by_all)
check('歌词目录描述里写「歌词」', '歌词' in by_all.get('Lyrics', {}).get('desc', ''),
      by_all.get('Lyrics'))
check('只关一个开关只放出一类',
      [i['rel'] for i in find_empty_dirs(CARD, {'keep_lyrics': False,
                                                'keep_playlists': True})['items']]
      .count('Lyrics') == 1
      and 'Playlist' not in [i['rel'] for i in find_empty_dirs(
          CARD, {'keep_lyrics': False, 'keep_playlists': True})['items']])

# 移动 B 与 空壳
mv = move_dirs(CARD, ['专辑B', '空壳'])
check('移动 2 个目录', sorted(mv['moved']) == ['专辑B', '空壳'], mv)
check('原位置已消失', not os.path.exists(os.path.join(CARD, '专辑B'))
      and not os.path.exists(os.path.join(CARD, '空壳')))
check('回收区里有内容', os.path.isdir(os.path.join(CARD, TRASH_DIR, '专辑B')))
check('封面跟着搬走', os.path.isfile(os.path.join(CARD, TRASH_DIR, '专辑B', 'cover.jpg')))
st = trash_stat(CARD)
check('回收区 2 个（B / 空壳）', st['count'] == 2, st['count'])
check('回收区总数带文件数', all(i['files'] > 0 or i['dest'].endswith('空壳') for i in st['items']), st['items'])

# 连锁清父目录：只移 Z/w（Z 不在候选里是因为它会被当最外层，这里手动指定）
mv2 = move_dirs(CARD, ['Z/w'])
check('移动后父目录被清掉', mv2['pruned'] == ['Z'], mv2)

# 恢复 1 个
dest_b = [i['dest'] for i in trash_stat(CARD)['items'] if i['rel'] == '专辑B'][0]
rs = restore_dirs(CARD, [dest_b])
check('恢复 1 个', rs['restored'] == ['专辑B'], rs)
check('恢复后封面回来了', os.path.isfile(os.path.join(CARD, '专辑B', 'cover.jpg')))
check('恢复后回收区还剩 2 个', rs['left'] == 2, rs['left'])

# 彻底删除剩下的
dest_left = trash_stat(CARD)['items'][0]['dest']
pg = purge_dirs(CARD, [dest_left])
check('彻底删除 1 个', pg['purged'] == [dest_left], pg)
check('目录树没了', not os.path.exists(os.path.join(CARD, dest_left.replace('/', os.sep))))
check('还剩 1 个', trash_stat(CARD)['count'] == 1, trash_stat(CARD)['count'])
pg2 = purge_dirs(CARD, [trash_stat(CARD)['items'][0]['dest']])
check('再删 1 个', len(pg2['purged']) == 1, pg2)
check('回收区清空', trash_stat(CARD)['count'] == 0)
check('回收区目录被收掉', not os.path.isdir(os.path.join(CARD, TRASH_DIR)),
      os.path.isdir(os.path.join(CARD, TRASH_DIR)))

# 越界
put(os.path.join(CARD, 'keep.jpg'))
bad = purge_dirs(CARD, ['../keep.jpg', TRASH_DIR + '/../../keep.jpg'])
check('越界被拒', len(bad['purged']) == 0 and len(bad['errors']) == 2, bad)
check('keep.jpg 还在', os.path.exists(os.path.join(CARD, 'keep.jpg')))

# 恢复后再查，已恢复的目录应重新出现在候选里
r2 = find_empty_dirs(CARD)
check('恢复的目录重新成为候选', '专辑B' in [i['rel'] for i in r2['items']],
      [i['rel'] for i in r2['items']])

# v1.7.3：move/restore 的 dest 边界
os.makedirs(os.path.join(CARD, '空壳2'))
bad2 = move_dirs(CARD, ['空壳2'], dest='../evil')
check('move_dirs 的 .. dest 被拒', not bad2['moved'] and bad2['errors'], bad2)
check('目录未被动', os.path.isdir(os.path.join(CARD, '空壳2')))
bad3 = restore_dirs(CARD, ['../专辑B'])
check('restore_dirs 的越界 dest 被拒', not bad3['restored'] and bad3['conflicts'], bad3)

try:
    os.remove(cache_file(CARD))
except OSError:
    pass
shutil.rmtree(BASE, ignore_errors=True)
print('\n通过 %d / 失败 %d' % (ok, fail))
print('残留：目录', os.path.isdir(BASE), '| 缓存', os.path.exists(cache_file(CARD)))
sys.exit(0 if not fail else 1)
