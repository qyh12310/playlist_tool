# -*- coding: utf-8 -*-
"""m3u 相关：查找卡上的列表、生成、编码与换行、盘符批量重写。"""
import os

from config import DRIVE_RE, SKIP_DIRS
from core import norm_sep, read_any, write_text

def find_m3u(root, limit=4000):
    root = os.path.abspath(root)
    found = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in SKIP_DIRS and not d.startswith('.')]
        for fn in filenames:
            if os.path.splitext(fn)[1].lower() in ('.m3u', '.m3u8'):
                full = os.path.join(dirpath, fn)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                found.append({
                    'path': full,
                    'rel': os.path.relpath(full, root).replace('\\', '/'),
                    'name': fn, 'size': st.st_size, 'mtime': int(st.st_mtime),
                })
                if len(found) >= limit:
                    return found
    found.sort(key=lambda f: f['rel'].lower())
    return found


def missing_rels(rels, root):
    """算出 rels 里在卡上找不到文件的那几条（保存前提醒用）。
    只做 isfile 判断，不读标签、不改任何状态；rel 一律用 / 分隔。"""
    out = []
    for rel in rels:
        rel = str(rel or '').replace('\\', '/').strip('/')
        if not rel:
            continue
        if not os.path.isfile(os.path.join(root, rel.replace('/', os.sep))):
            out.append(rel)
    return out


def build_lines(rels, root, out_dir, mode, prefix, sep, header, extinf_map=None):
    lines, warns = [], []
    if header == 'extm3u':
        lines.append('#EXTM3U')
    for rel in rels:
        full = os.path.join(root, rel.replace('/', os.sep))
        name = os.path.basename(rel)
        if mode == 'device':
            p = prefix.rstrip('\\/') + sep + rel.replace('/', sep)
        elif mode == 'relative':
            p = os.path.relpath(full, out_dir)
            if p.startswith('..'):
                warns.append('「%s」不在播放列表所在目录内，相对路径会带 ..\\，若播放器不支持请改用设备路径' % name)
            p = norm_sep(p, sep)
        else:
            p = norm_sep(full, sep)
        if header == 'extinf':
            dur = (extinf_map or {}).get(rel, -1)
            lines.append('#EXTINF:%s,%s' % (dur, os.path.splitext(name)[0]))
        lines.append(p)
    return lines, warns


def parse_m3u(path, card_root):
    """读一个 m3u，把每行路径映射回「相对卡根」的形式，供界面载入后再编辑。
    `#` 开头的行与 UNC 路径不算曲目；相对路径按 m3u 所在目录解析。"""
    lines, src_enc = read_any(path)
    root = os.path.abspath(card_root)
    m3u_dir = os.path.dirname(os.path.abspath(path))
    entries, unresolved, header = [], [], []
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s.startswith('#'):
            header.append(s)
            continue
        if s.startswith('\\\\'):
            unresolved.append(s)
            continue
        m = DRIVE_RE.match(s)
        if m:
            rel = s[m.end():].replace('\\', '/')
        elif os.path.isabs(s):
            rel = s.lstrip('\\/').replace('\\', '/')      # /music/x.flac 按卡根算
        else:
            full = os.path.normpath(os.path.join(m3u_dir, s.replace('/', os.sep)))
            try:
                rel = os.path.relpath(full, root).replace(os.sep, '/')
            except ValueError:
                unresolved.append(s)
                continue
            if rel.startswith('..'):
                unresolved.append(s)
                continue
        rel = rel.strip('/')
        if not rel:
            unresolved.append(s)
            continue
        entries.append({'rel': rel, 'line': s})
    return {'path': os.path.abspath(path), 'name': os.path.basename(path),
            'rel': os.path.relpath(os.path.abspath(path), root).replace(os.sep, '/'),
            'encoding': src_enc, 'count': len(entries),
            'entries': entries, 'unresolved': unresolved, 'header': header[:6],
            'has_extm3u': any(x.upper().startswith('#EXTM3U') for x in header)}


def rewrite_one(path, card_root, mode, prefix, sep, encoding, backup=True):
    lines, src_enc = read_any(path)
    m3u_dir = os.path.dirname(os.path.abspath(path))
    out, changed = [], 0
    for raw in lines:
        s = raw.rstrip('\r\n')
        if not s.strip() or s.lstrip().startswith('#'):
            out.append(s)
            continue
        m = DRIVE_RE.match(s)
        if m:
            tail = s[m.end():]
        elif s.startswith('\\\\'):
            out.append(s)          # UNC 路径不动
            continue
        else:
            tail = s.lstrip('\\/')  # 本来就是相对路径
        tail = tail.replace('\\', '/')
        if mode == 'device':
            new = prefix.rstrip('\\/') + sep + tail.replace('/', sep)
        elif mode == 'local':
            drive = os.path.splitdrive(os.path.abspath(card_root))[0]
            new = drive + sep + tail.replace('/', sep)
        else:  # relative
            full = os.path.join(card_root, tail.replace('/', os.sep))
            new = norm_sep(os.path.relpath(full, m3u_dir), sep)
        if new != s:
            changed += 1
        out.append(new)
    result = {
        'path': path, 'changed': changed, 'total': len([x for x in out if x.strip() and not x.lstrip().startswith('#')]),
        'src_encoding': src_enc, 'before': lines[:6], 'after': out[:6],
    }
    if changed:
        if backup:
            bak = path + '.bak'
            if not os.path.exists(bak):
                open(bak, 'wb').write(open(path, 'rb').read())
            result['backup'] = bak
        write_text(path, out, encoding)
        result['written'] = True
    else:
        result['written'] = False
    return result


def rewrite_one_preview(path, lines, card_root, mode, prefix, sep):
    m3u_dir = os.path.dirname(os.path.abspath(path))
    out, changed = [], 0
    for raw in lines:
        s = raw.rstrip('\r\n')
        if not s.strip() or s.lstrip().startswith('#'):
            out.append(s)
            continue
        m = DRIVE_RE.match(s)
        tail = s[m.end():] if m else s.lstrip('\\/')
        if s.startswith('\\\\'):
            out.append(s)
            continue
        tail = tail.replace('\\', '/')
        if mode == 'device':
            new = prefix.rstrip('\\/') + sep + tail.replace('/', sep)
        elif mode == 'local':
            drive = os.path.splitdrive(os.path.abspath(card_root))[0] if card_root else ''
            new = (drive or '?') + sep + tail.replace('/', sep)
        else:
            full = os.path.join(card_root, tail.replace('/', os.sep))
            new = norm_sep(os.path.relpath(full, m3u_dir), sep)
        changed += int(new != s)
        out.append(new)
    return {'path': path, 'changed': changed,
            'total': len([x for x in out if x.strip() and not x.lstrip().startswith('#')]),
            'before': lines[:6], 'after': out[:6], 'dry': True}
