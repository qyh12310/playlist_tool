# -*- coding: utf-8 -*-
"""扫描与索引：目录枚举、标签并发读取、后台任务（全量 / 增量 / 补全标签）。"""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import AUDIO_EXTS, SKIP_DIRS, TAG_VER
from core import _sort_files, load_cache, natural_key, save_cache
from tags import read_tags

JOBS = {}
JOBS_LOCK = threading.Lock()

def scan_audio(root, with_tags=True, limit=80000):
    """递归扫描音频文件；with_tags=True 时顺带读标签（只读文件头，不解析音频）"""
    root = os.path.abspath(root)
    raw = []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name.lower() not in SKIP_DIRS and not e.name.startswith('.'):
                            stack.append(e.path)
                    elif os.path.splitext(e.name)[1].lower() in AUDIO_EXTS:
                        st = e.stat()
                        raw.append((e.path, e.name, st.st_size))
                        if len(raw) >= limit:
                            stack = []
                            break
                except OSError:
                    continue
    files = []
    for full, name, size in raw:
        rel = os.path.relpath(full, root).replace('\\', '/')
        item = {
            'rel': rel, 'name': name, 'dir': os.path.dirname(rel),
            'size': size, 'ext': os.path.splitext(name)[1][1:].lower(),
        }
        if with_tags:
            t = read_tags(full)
            if t:
                item['tag'] = t
        files.append(item)
    files.sort(key=lambda f: (natural_key(f['dir']), natural_key(f.get('tag', {}).get('title') or f['name'])))
    return files, len(raw) >= limit


# ---------------------------------------------------------------- 后台扫描任务
def _job_new(kind, root, sub):
    jid = '%d' % int(time.time() * 1000 % 100000000)
    job = {'id': jid, 'kind': kind, 'root': root, 'sub': sub,
           'phase': 'enum', 'found': 0, 'done': 0, 'total': 0, 'bad': 0,
           'current': '', 't0': time.time(), 't1': None, 'error': None,
           'cancel': False, 'files': [], 'added': 0, 'removed': 0}
    with JOBS_LOCK:
        JOBS[jid] = job
        for k in list(JOBS)[:-8]:
            JOBS.pop(k, None)
    return job


def _tag_task(full):
    try:
        return read_tags(full, strict=True), True
    except OSError:
        return {}, False
    except Exception:
        return {}, True


def _strip(entries):
    out = []
    for it in entries:
        e = {k: v for k, v in it.items() if k != '_full'}
        out.append(e)
    return out


def _sort_files(entries):
    entries.sort(key=lambda f: (natural_key(f['dir']),
                                natural_key((f.get('tag') or {}).get('title') or f['name'])))


def _merge_save(root, sub, entries, bad):
    if sub:
        old = load_cache(root) or {'files': []}
        pref = sub.replace('\\', '/').strip('/') + '/'
        keep = [f for f in old['files'] if not f['rel'].startswith(pref)]
        merged = keep + entries
        _sort_files(merged)
        # 增量只重读了这次新扫的那部分，旧条目还是老解析器的结果 → 不动 tagver
        save_cache(root, merged, bad=bad)
        return len(entries) - len([f for f in old['files'] if f['rel'].startswith(pref)])
    # 整卡重建：所有标签都是当前解析器读出来的，标记为当前版本
    save_cache(root, entries, bad=bad, tagver=TAG_VER)
    return len(entries)


def _scan_worker(job, workers=8, with_tags=True):
    """两阶段：先把文件名扫出来（秒级，UI 立刻可用），标签再在后台补"""
    root, sub = job['root'], job['sub']
    base = os.path.join(root, sub.replace('/', os.sep)) if sub else root
    try:
        entries = []
        stack = [base]
        while stack:
            if job['cancel']:
                job['phase'] = 'cancelled'
                return
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if e.name.lower() not in SKIP_DIRS and not e.name.startswith('.'):
                                stack.append(e.path)
                        elif os.path.splitext(e.name)[1].lower() in AUDIO_EXTS:
                            st = e.stat()
                            rel = os.path.relpath(e.path, root).replace('\\', '/')
                            entries.append({
                                'rel': rel, 'name': e.name,
                                'dir': os.path.dirname(rel), 'size': st.st_size,
                                'ext': os.path.splitext(e.name)[1][1:].lower(),
                                '_full': e.path})
                            job['found'] = len(entries)
                            if len(entries) % 40 == 0:
                                job['current'] = rel
                    except OSError:
                        continue
        for it in entries:
            if it['size'] == 0:          # 0 字节 = 目录项在、内容没了（中断拷贝残留）
                it['bad'] = 1
                it['empty'] = 1
        job['bad'] += sum(1 for it in entries if it.get('bad'))
        _sort_files(entries)
        job['files'] = entries
        job['phase'] = 'tags'
        job['total'] = len(entries)
        job['enumerated'] = True
        # 先把「只有文件名」的索引落盘，UI 马上就能用
        _merge_save(root, sub, _strip(entries), job['bad'])
        if not with_tags or not entries:
            job['done'] = job['total']
            job['added'] = _merge_save(root, sub, _strip(entries), job['bad'])
            job['phase'] = 'done'
            return
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = [ex.submit(_tag_task, it['_full']) for it in entries]
            for fut, it in zip(futs, entries):
                try:
                    tags, ok = fut.result()
                except Exception:
                    tags, ok = {}, True
                if tags:
                    it['tag'] = tags
                if not ok and not it.get('bad'):
                    it['bad'] = 1
                    job['bad'] += 1
                job['done'] += 1
                job['current'] = it['rel']
                if job['done'] % 200 == 0:
                    _merge_save(root, sub, _strip(entries), job['bad'])
                if job['cancel']:
                    ex.shutdown(wait=False, cancel_futures=True)
                    job['added'] = _merge_save(root, sub, _strip(entries), job['bad'])
                    job['phase'] = 'cancelled'
                    return
        job['added'] = _merge_save(root, sub, _strip(entries), job['bad'])
        job['phase'] = 'done'
    except Exception as e:
        import traceback
        traceback.print_exc()
        job['error'] = '%s: %s' % (type(e).__name__, e)
        job['phase'] = 'error'
    finally:
        job['t1'] = time.time()


def _need_tag(f):
    t = f.get('tag') or {}
    return not t.get('title') or not t.get('artist') or not t.get('album')


# 缺失比例上限：超过就判为「盘不对 / 卡没插好」，宁可不动索引
VERIFY_GUARD = 0.3


def _stat_task(full):
    """True=在, False=确实没有, None=其它错误（权限/占用之类，不算缺失）"""
    try:
        os.stat(full)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return None


def _verify_worker(job, workers=8):
    """逐条 stat 索引里的文件，剔除已经不存在的；只 stat 不读内容，比读标签快得多。
    卡没插好/盘符变了的时候，所有条目都会 stat 失败，所以必须带缺失比例保护。"""
    root = job['root']
    try:
        c = load_cache(root)
        if not c:
            job['phase'] = 'error'
            job['error'] = '这个目录还没有索引，先扫描一次'
            return
        files = c['files']
        job['files'] = files
        job['phase'] = 'verify'
        job['found'] = len(files)
        job['total'] = len(files)
        job['removed'] = 0
        missing, other_err = [], 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = {ex.submit(_stat_task,
                              os.path.join(root, f['rel'].replace('/', os.sep))): f
                    for f in files}
            for fut in as_completed(futs):
                f = futs[fut]
                try:
                    r = fut.result()
                except Exception:
                    r = None
                if r is False:
                    missing.append(f['rel'])
                elif r is None:
                    other_err += 1
                job['done'] += 1
                job['current'] = f['rel']
                if job['cancel']:
                    ex.shutdown(wait=False, cancel_futures=True)
                    break
        if job['cancel']:
            job['phase'] = 'cancelled'
            return
        if not missing:
            job['phase'] = 'done'
            return
        ratio = len(missing) / max(1, len(files))
        if ratio > VERIFY_GUARD:
            job['phase'] = 'error'
            job['error'] = ('%d / %d 条（%.0f%%）找不到文件，超过 %.0f%% 上限——'
                            '多半是卡没插好或盘符不对，索引未改动'
                            % (len(missing), len(files), ratio * 100, VERIFY_GUARD * 100))
            job['missing_sample'] = missing[:20]
            return
        gone = set(missing)
        keep = [f for f in files if f['rel'] not in gone]
        save_cache(root, keep, bad=c.get('bad', 0))
        job['files'] = keep
        job['removed'] = len(files) - len(keep)
        job['missing_sample'] = missing[:20]
        job['phase'] = 'done'
    except Exception as e:
        import traceback
        traceback.print_exc()
        job['error'] = '%s: %s' % (type(e).__name__, e)
        job['phase'] = 'error'
    finally:
        job['t1'] = time.time()


def _retag_worker(job, workers=8):
    """重读**所有**条目的标签，但不重新遍历目录 —— 比「重建全部」省掉扫描那一段。

    用途：标签解析器升级后（缓存里的 tagver 比当前低），把旧解析结果换掉。
    这里以解析器为准整体替换 tag：解析器说没有就是没有（比如清空的全问号字段），
    不像「补全标签」那样只补缺失字段。"""
    root = job['root']
    try:
        c = load_cache(root)
        if not c:
            job['phase'] = 'error'
            job['error'] = '这个目录还没有索引，先扫描一次'
            return
        files = c['files']
        need = [f for f in files if not f.get('empty')]
        job['files'] = files
        job['phase'] = 'tags'
        job['found'] = len(files)
        job['total'] = len(need)
        changed = 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = {ex.submit(_tag_task, os.path.join(root, f['rel'].replace('/', os.sep))): f
                    for f in need}
            for fut in as_completed(futs):
                f = futs[fut]
                try:
                    tags, _ok = fut.result()
                except Exception:
                    tags = {}
                new = {k: v for k, v in (tags or {}).items() if v}
                old = f.get('tag') or {}
                if new != {k: v for k, v in old.items() if v}:
                    changed += 1
                if new:
                    f['tag'] = new
                elif old:
                    f['tag'] = {}
                job['done'] += 1
                job['current'] = f['rel']
                if job['cancel']:
                    ex.shutdown(wait=False, cancel_futures=True)
                    break
        job['added'] = changed
        if not job['cancel']:
            save_cache(root, files, bad=c.get('bad', 0), tagver=TAG_VER)
        job['phase'] = 'cancelled' if job['cancel'] else 'done'
    except Exception as e:
        import traceback
        traceback.print_exc()
        job['error'] = '%s: %s' % (type(e).__name__, e)
        job['phase'] = 'error'
    finally:
        job['t1'] = time.time()


def _repair_worker(job, workers=8):
    """只重读「缺曲名/歌手/专辑」的文件，其余索引与顺序原样保留"""
    root = job['root']
    try:
        c = load_cache(root)
        if not c:
            job['phase'] = 'error'
            job['error'] = '这个目录还没有索引，先扫描一次'
            return
        files = c['files']
        need = [f for f in files if _need_tag(f) and not f.get('empty')]
        job['files'] = files
        job['phase'] = 'tags'
        job['found'] = len(files)
        job['total'] = len(need)
        fixed = 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = {ex.submit(_tag_task, os.path.join(root, f['rel'].replace('/', os.sep))): f
                    for f in need}
            for fut in as_completed(futs):
                f = futs[fut]
                try:
                    tags, _ok = fut.result()
                except Exception:
                    tags = {}
                if tags and (tags.get('title') or tags.get('artist') or tags.get('album')):
                    old = f.get('tag') or {}
                    old.update({k: v for k, v in tags.items() if v})
                    f['tag'] = old
                    fixed += 1
                job['done'] += 1
                job['current'] = f['rel']
                if job['cancel']:
                    ex.shutdown(wait=False, cancel_futures=True)
                    break
        job['added'] = fixed
        save_cache(root, files, bad=c.get('bad', 0))
        job['phase'] = 'cancelled' if job['cancel'] else 'done'
    except Exception as e:
        import traceback
        traceback.print_exc()
        job['error'] = '%s: %s' % (type(e).__name__, e)
        job['phase'] = 'error'
    finally:
        job['t1'] = time.time()
