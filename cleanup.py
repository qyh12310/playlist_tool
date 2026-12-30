# -*- coding: utf-8 -*-
"""空文件夹清理：找出「没有任何音乐文件」的目录（哪怕还留着封面、说明、快捷方式），
整目录移到 `_empty_trash`，可恢复、可彻底删除。"""
import json
import os
import shutil
import time
from collections import Counter

from config import AUDIO_EXTS, LYRIC_EXTS, PLAYLIST_EXTS, SKIP_DIRS
from core import is_junk_file, load_cache, locked_cache, save_cache, skip_dir

TRASH_DIR = '_empty_trash'
IMG_EXT = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp', '.tif', '.tiff'}
DOC_EXT = {'.txt', '.nfo', '.log', '.cue', '.m3u', '.m3u8', '.pdf', '.doc', '.docx',
           '.htm', '.html', '.url', '.lnk', '.ini', '.md', '.db', '.sfv'} | LYRIC_EXTS

# 「歌词文件夹」「播放列表文件夹」虽然不是音乐目录，但通常要留着，默认排除
CLEAN_OPTS_DEFAULT = {'keep_lyrics': True, 'keep_playlists': True}
# 目录名命中这些词就认定用途（前提是整棵子树没有音频，按名字排除不会误伤音乐）
LYRIC_DIR_KW = ('lyric', 'lrc', '歌词', '歌詞')
PLAYLIST_DIR_KW = ('playlist', '播放列表', '歌单', '歌單', 'm3u')
_CN = {'.jpg': '图片', '.jpeg': '图片', '.png': '图片', '.bmp': '图片', '.gif': '图片',
       '.webp': '图片', '.tif': '图片', '.tiff': '图片',
       '.lrc': '歌词', '.lrcx': '歌词', '.qrc': '歌词', '.krc': '歌词', '.lr2': '歌词',
       '.lys': '歌词', '.smi': '歌词',
       '.txt': '文本', '.nfo': 'nfo', '.log': '日志', '.cue': 'cue', '.m3u': '列表',
       '.m3u8': '列表', '.pdf': 'PDF', '.doc': '文档', '.docx': '文档', '.htm': '网页',
       '.html': '网页', '.url': '快捷方式', '.lnk': '快捷方式', '.ini': '配置',
       '.md': '文档', '.db': '数据库', '.sfv': '校验', '.torrent': '种子',
       '.rmvb': '视频', '.mp4': '视频', '.mkv': '视频', '.avi': '视频', '.wmv': '视频',
       '.zip': '压缩包', '.rar': '压缩包', '.7z': '压缩包', '.iso': '镜像',
       '.exe': '程序', '.bat': '脚本', '.ps1': '脚本'}
MAX_DEPTH = 24


def _kind_key(ext):
    if ext in IMG_EXT:
        return 'img'
    if ext in DOC_EXT:
        return 'doc'
    return ext or '其他'


def _desc(kinds):
    """kinds: {ext: count} -> '图片 21 · 种子 1'"""
    agg = Counter()
    for ext, n in kinds.items():
        agg[_CN.get(ext, _kind_key(ext))] += n
    return ' · '.join('%s %d' % (k, v) for k, v in agg.most_common(4))


def _classify(kinds):
    if not kinds:
        return 'empty'
    if all(e in IMG_EXT or e in DOC_EXT for e in kinds):
        return 'media'       # 只剩封面/说明/快捷方式，事实意义上的空
    return 'other'           # 还夹着视频、压缩包之类，删前最好看一眼


def _dir_kind(name, kinds):
    """'lyrics' / 'playlist' / None —— 整棵子树里只有歌词或只有播放列表时返回类别。
    先看目录名（Lyrics 里常混着 cover.jpg），再看内容（名字平平无奇但全是 .lrc）。
    调用前提：该目录子树里没有任何音频文件。"""
    low = (name or '').lower()
    if any(k in low for k in LYRIC_DIR_KW):
        return 'lyrics'
    if any(k in low for k in PLAYLIST_DIR_KW):
        return 'playlist'
    if kinds:
        exts = set(kinds)
        if exts <= LYRIC_EXTS:
            return 'lyrics'
        if exts <= PLAYLIST_EXTS:
            return 'playlist'
    return None


def find_empty_dirs(root, opts=None, limit=4000):
    """返回子树里没有任何音频文件的目录；只保留最外层（祖先已在列表里的不再重复）。
    opts: {'keep_lyrics': bool, 'keep_playlists': bool} —— 为真时把歌词/播放列表目录排除掉"""
    base = os.path.abspath(root)
    opts = dict(CLEAN_OPTS_DEFAULT, **(opts or {}))
    found = []

    def walk(d, depth):
        """返回 (子树里有音频, 文件数, 总字节, 扩展名计数)；后三项含所有子孙，便于判断「还剩什么」"""
        if depth > MAX_DEPTH:
            return True, 0, 0, Counter()   # 太深的不碰，按「有内容」处理，宁漏不误
        has_audio = False
        nfiles, size, kinds = 0, 0, Counter()
        try:
            entries = list(os.scandir(d))
        except OSError:
            return True, 0, 0, Counter()
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    if skip_dir(e.name, os.path.basename(d)):
                        continue
                    sub_audio, n, s, k = walk(e.path, depth + 1)
                    if sub_audio:
                        has_audio = True
                    nfiles += n
                    size += s
                    kinds.update(k)
                else:
                    if is_junk_file(e.name):
                        continue        # AppleDouble/系统缓存不算内容，._x.flac 也不是音频
                    ext = os.path.splitext(e.name)[1].lower()
                    nfiles += 1
                    try:
                        size += e.stat().st_size
                    except OSError:
                        pass
                    kinds[ext] += 1
                    if ext in AUDIO_EXTS:
                        has_audio = True
            except OSError:
                continue
        if not has_audio and os.path.normcase(d) != os.path.normcase(base):
            found.append({'rel': os.path.relpath(d, base).replace(os.sep, '/'),
                          'name': os.path.basename(d), 'files': nfiles,
                          'size': size, 'kinds': dict(kinds)})
            if len(found) >= limit:
                raise _Full()
        return has_audio, nfiles, size, kinds

    try:
        walk(base, 0)
    except _Full:
        pass

    # 只留最外层：A 和 A/B 都没音乐时，删 A 就够了
    rels = {f['rel'] for f in found}
    tops = []
    for f in found:
        parent = f['rel'].rpartition('/')[0]
        if parent and parent in rels:
            continue
        tops.append(f)

    items = []
    skipped = {'lyrics': 0, 'playlist': 0}
    for f in tops:
        kind = _dir_kind(f['name'], f['kinds'])
        if kind and opts.get('keep_lyrics' if kind == 'lyrics' else 'keep_playlists', True):
            skipped[kind] += 1
            continue
        cls = _classify(f['kinds'])
        items.append({'rel': f['rel'], 'name': f['name'], 'cls': cls, 'kind': kind,
                      'files': f['files'], 'size': f['size'],
                      'desc': _desc(f['kinds']) or '空目录',
                      'kinds': f['kinds']})
    items.sort(key=lambda x: (-x['size'], x['rel'].lower()))
    stat = {'dirs': len(items), 'files': sum(i['files'] for i in items),
            'size': sum(i['size'] for i in items),
            'skipped_lyrics': skipped['lyrics'],
            'skipped_playlists': skipped['playlist']}
    for k in ('empty', 'media', 'other'):
        stat[k] = sum(1 for i in items if i['cls'] == k)
    return {'items': items, 'stat': stat, 'dir': TRASH_DIR, 'opts': opts}


class _Full(Exception):
    pass


# ---------------------------------------------------------------- 回收区
def _manifest_path(root):
    return os.path.join(os.path.abspath(root), TRASH_DIR, '_manifest.json')


def _load_manifest(root):
    try:
        with open(_manifest_path(root), encoding='utf-8') as f:
            j = json.load(f)
        return j if isinstance(j, list) else []
    except Exception:
        return []


def _save_manifest(root, items):
    p = _manifest_path(root)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(items, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


def _dir_stat(full):
    n = size = 0
    kinds = Counter()
    for dp, dn, fn in os.walk(full, onerror=lambda e: None):
        for f in fn:
            n += 1
            try:
                size += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
            kinds[os.path.splitext(f)[1].lower()] += 1
    return n, size, kinds


def _prune_empty_parents(base, start):
    """移动/删除目录后，把变成完全空的父目录也删掉（只删真空，不删卡根与回收区）"""
    base_n = os.path.normcase(base).rstrip(os.sep)
    cur = os.path.dirname(os.path.abspath(start))
    removed = []
    while os.path.normcase(cur).startswith(base_n + os.sep) and os.path.normcase(cur) != base_n:
        if os.path.basename(cur).lower() == TRASH_DIR or os.path.basename(cur).lower() in SKIP_DIRS:
            break
        try:
            if os.listdir(cur):
                break
        except OSError:
            break
        try:
            os.rmdir(cur)
        except OSError:
            break
        removed.append(os.path.relpath(cur, base).replace(os.sep, '/'))
        cur = os.path.dirname(cur)
    return removed


@locked_cache
def _index_drop(base, rels):
    """从索引里去掉这些目录下的条目（正常情况本来就没有，防手工放进去的音轨）"""
    c = load_cache(base)
    if not c:
        return 0
    prefixes = tuple(r.rstrip('/') + '/' for r in rels)
    keep = [f for f in c['files'] if not f['rel'].startswith(prefixes)]
    if len(keep) != len(c['files']):
        save_cache(base, keep, bad=c.get('bad', 0))
        return len(c['files']) - len(keep)
    return 0


@locked_cache
def move_dirs(root, rels, dest=TRASH_DIR):
    base = os.path.abspath(root)
    # dest 与 rels 一样必须是卡内相对路径：.. 能把目录搬出卡（与 dupes.move_dupes 同校验）
    dest = str(dest or TRASH_DIR).replace('\\', '/').strip('/')
    if not dest or '..' in dest.split('/') or ':' in dest.split('/')[0]:
        return {'moved': [], 'errors': [{'rel': '', 'err': '目标目录非法'}],
                'dest': TRASH_DIR, 'pruned': []}
    moved, errs, pruned = [], [], []
    man = _load_manifest(root)
    for rel in rels or []:
        rel = str(rel).replace('\\', '/').strip('/')
        if not rel or '..' in rel.split('/'):
            errs.append({'rel': rel, 'err': '路径非法'})
            continue
        src = os.path.join(base, rel.replace('/', os.sep))
        if not os.path.isdir(src):
            errs.append({'rel': rel, 'err': '目录不存在'})
            continue
        dst = os.path.join(base, dest, rel.replace('/', os.sep))
        n = 1
        base_dst = dst
        while os.path.exists(dst):
            dst = '%s(%d)' % (base_dst, n)
            n += 1
        try:
            cnt, size, kinds = _dir_stat(src)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
        except OSError as e:
            errs.append({'rel': rel, 'err': str(e)})
            continue
        moved.append(rel)
        man.append({'rel': rel, 'dest': os.path.relpath(dst, base).replace(os.sep, '/'),
                    'files': cnt, 'size': size, 'ts': int(time.time()),
                    'desc': _desc(kinds) or '空目录'})
    if moved:
        _save_manifest(root, man)
        _index_drop(base, moved)
        for rel in moved:
            pruned += _prune_empty_parents(base, os.path.join(base, rel.replace('/', os.sep)))
    return {'moved': moved, 'errors': errs, 'dest': dest, 'pruned': pruned}


def trash_items(root):
    """回收区明细（目录为单位，大小与内容是移动时的快照）"""
    base = os.path.abspath(root)
    man = _load_manifest(root)
    items, seen = [], set()
    for m in man:
        dest = m.get('dest')
        if not dest or dest in seen:
            continue
        full = os.path.join(base, dest.replace('/', os.sep))
        if not os.path.isdir(full):
            continue
        seen.add(dest)
        items.append({'dest': dest, 'rel': m.get('rel') or '',
                      'files': m.get('files', 0), 'size': m.get('size', 0),
                      'desc': m.get('desc', ''), 'ts': m.get('ts', 0)})
    # 手工拖进回收区、没有清单的目录
    rd = os.path.join(base, TRASH_DIR)
    for e in sorted(os.listdir(rd)) if os.path.isdir(rd) else []:
        if e.lower() == '_manifest.json' or e.startswith('.'):
            continue
        full = os.path.join(rd, e)
        if not os.path.isdir(full):
            continue
        dest = TRASH_DIR + '/' + e
        if any(i['dest'] == dest or i['dest'].startswith(dest + '/') for i in items):
            continue
        n, size, kinds = _dir_stat(full)
        items.append({'dest': dest, 'rel': '', 'files': n, 'size': size,
                      'desc': _desc(kinds) or '空目录', 'ts': 0})
    items.sort(key=lambda x: (-x['size'], x['dest'].lower()))
    return items


def trash_stat(root):
    items = trash_items(root)
    return {'count': len(items), 'size': sum(i['size'] for i in items),
            'dir': TRASH_DIR, 'items': items}


@locked_cache
def restore_dirs(root, dests=None):
    base = os.path.abspath(root)
    rd_norm = os.path.normcase(os.path.join(base, TRASH_DIR)).rstrip(os.sep) + os.sep
    man = _load_manifest(root)
    by_dest = {m.get('dest'): m for m in man if m.get('dest')}
    todo = [d for d in (dests or []) if d] or [i['dest'] for i in trash_items(root)]
    restored, conflicts, missing, done = [], [], [], set()
    for dest in todo:
        dest = str(dest).replace('\\', '/').strip('/')
        src = os.path.normpath(os.path.join(base, dest.replace('/', os.sep)))
        # 与 purge 同一套边界：只认回收区内的路径，防 .. 借恢复之名搬卡外目录
        if not dest.startswith(TRASH_DIR + '/') \
                or not os.path.normcase(src).startswith(rd_norm):
            conflicts.append({'dest': dest, 'err': '不在回收区'})
            continue
        if not os.path.isdir(src):
            missing.append(dest)
            continue
        rel = (by_dest.get(dest) or {}).get('rel')
        if not rel:
            conflicts.append({'dest': dest, 'err': '没有原路径记录，无法自动恢复（手工拖入的）'})
            continue
        if '..' in rel.replace('\\', '/').split('/') or ':' in rel.split('/')[0]:
            conflicts.append({'dest': dest, 'rel': rel, 'err': '原路径记录非法，未恢复'})
            continue
        target = os.path.join(base, rel.replace('/', os.sep))
        if os.path.exists(target):
            conflicts.append({'dest': dest, 'rel': rel, 'err': '原位置已有同名目录，未覆盖'})
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(src, target)
        except OSError as e:
            conflicts.append({'dest': dest, 'rel': rel, 'err': str(e)})
            continue
        restored.append(rel)
        done.add(dest)
    if restored:
        left = [m for m in man if m.get('dest') not in done]
        if left:
            _save_manifest(root, left)
        else:
            try:
                os.remove(_manifest_path(root))
            except OSError:
                pass
        _clean_trash_dirs(base, os.path.join(base, TRASH_DIR),
                          [m['dest'] for m in left if m.get('dest')])
    return {'restored': restored, 'conflicts': conflicts, 'missing': missing,
            'left': len(trash_items(root))}


def _clean_trash_dirs(base, rd, keep=()):
    """清掉回收区里变空的目录壳。keep 是清单里还留着的 dest，
    绝不能当空壳删掉——否则批量删 1 个会把其它真空目录一起抹掉。"""
    keep_set = {str(x).lower() for x in keep if x}
    stuck = []
    for _ in range(4):
        stuck = []
        for dp, dn, fn in os.walk(rd, topdown=False):
            if dp == rd:
                continue
            rel = os.path.relpath(dp, base).replace(os.sep, '/')
            if rel.lower() in keep_set:
                continue
            try:
                os.rmdir(dp)
            except OSError as e:
                stuck.append((rel, e.strerror))
        if not stuck:
            break
        time.sleep(0.25)
    if not keep_set:
        try:
            os.rmdir(rd)
        except OSError:
            pass
    return stuck


@locked_cache
def purge_dirs(root, dests):
    """彻底删除回收区里的目录（整棵树，不可恢复）"""
    base = os.path.abspath(root)
    rd = os.path.join(base, TRASH_DIR)
    rd_norm = os.path.normcase(rd).rstrip(os.sep) + os.sep
    man = _load_manifest(root)
    by_dest = {m.get('dest'): m for m in man if m.get('dest')}
    purged, errs, gone, gone_rel = [], [], set(), []
    total = 0
    for dest in dests or []:
        dest = str(dest).replace('\\', '/').strip('/')
        if not dest.startswith(TRASH_DIR + '/'):
            errs.append({'dest': dest, 'err': '不在回收区'})
            continue
        full = os.path.normpath(os.path.join(base, dest.replace('/', os.sep)))
        if not os.path.normcase(full).startswith(rd_norm):
            errs.append({'dest': dest, 'err': '路径越界'})
            continue
        if not os.path.isdir(full):
            errs.append({'dest': dest, 'err': '目录不存在'})
            continue
        try:
            n, size, _k = _dir_stat(full)
            shutil.rmtree(full)
        except OSError as e:
            errs.append({'dest': dest, 'err': str(e)})
            continue
        purged.append(dest)
        total += size
        gone.add(dest)
        rel = (by_dest.get(dest) or {}).get('rel')
        if rel:
            gone_rel.append(rel)
    if purged:
        left = [m for m in man if m.get('dest') not in gone]
        if left:
            _save_manifest(root, left)
        else:
            try:
                os.remove(_manifest_path(root))
            except OSError:
                pass
        if gone_rel:
            _index_drop(base, gone_rel)
        _clean_trash_dirs(base, rd, [m['dest'] for m in left if m.get('dest')])
    return {'purged': purged, 'bytes': total, 'errors': errs,
            'left': len(trash_items(root))}
