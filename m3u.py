# -*- coding: utf-8 -*-
"""m3u 相关：查找卡上的列表、生成、编码与换行、盘符批量重写。"""
import os
import re

from core import is_junk_file, norm_sep, read_any, skip_dir, write_text

# 设备路径前缀：Windows 盘符 A:–Z:、山灵固件的 TF1:（m1s NOTES §18.4）。
# Linux 挂载点 /mnt/mmc（M1s 的 TF 卡挂载点）单独按前缀剥。
DEVICE_RE = re.compile(r'^(?:[A-Za-z]:|TF\d+:)[\\/]')
MMC_PREFIX = '/mnt/mmc/'
M3U_LIMIT = 4000


def _abs_to_rel(s):
    """设备/挂载点写法 → 相对卡根；不是这类写法返回 None。"""
    m = DEVICE_RE.match(s)
    if m:
        return s[m.end():].replace('\\', '/')
    if s.startswith(MMC_PREFIX):
        return s[len(MMC_PREFIX):].replace('\\', '/')
    return None


def _line_tail(s, m3u_dir, card_root):
    """m3u 的一行路径 → 相对卡根的 tail；None = 原样保留（UNC / 卡外 / 无法解析）。
    相对路径按 **m3u 所在目录** 解析（标准 m3u 语义，与 parse_m3u 一致）——
    v1.7.3 之前 rewrite 把它当相对卡根，子目录里的相对路径列表会被静默改坏。"""
    if s.startswith('\\\\'):
        return None
    tail = _abs_to_rel(s)
    if tail is not None:
        return tail.replace('\\', '/')
    if os.path.isabs(s):
        return s.lstrip('\\/').replace('\\', '/')   # /music/x.flac 按卡根算（与 parse_m3u 一致）
    if not card_root:
        return None
    full = os.path.normpath(os.path.join(m3u_dir, s.replace('/', os.sep)))
    try:
        rel = os.path.relpath(full, os.path.abspath(card_root))
    except ValueError:
        return None
    if rel.startswith('..'):
        return None                                  # 指向卡外，重写不了，原样保留
    return rel.replace('\\', '/')


def find_m3u(root, limit=M3U_LIMIT):
    root = os.path.abspath(root)
    found = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames
                       if not skip_dir(d, os.path.basename(dirpath))]
        for fn in filenames:
            if is_junk_file(fn):
                continue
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
        rel = _abs_to_rel(s)
        if rel is None and os.path.isabs(s):
            rel = s.lstrip('\\/').replace('\\', '/')      # /music/x.flac 按卡根算
        elif rel is None:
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
        tail = _line_tail(s, m3u_dir, card_root)
        if tail is None:                # UNC / 卡外 / 无法解析：原样保留
            out.append(s)
            continue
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
        tail = _line_tail(s, m3u_dir, card_root)
        if tail is None:
            out.append(s)
            continue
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


def _safe_card_rel(s):
    """卡内相对路径才合法：.. 能跳出卡根，带盘符的绝对路径 likewise 不收。"""
    s = str(s or '').replace('\\', '/').strip().strip('/')
    if not s or '..' in s.split('/') or ':' in s.split('/')[0]:
        return None
    return s


def _rebuild_line(s, new_rel, m3u_dir, card_root):
    """按原行的写法重建路径：设备前缀（A:\\ / TF1: / /mnt/mmc/）、本机盘符、
    POSIX 绝对、相对，各保各的风格与分隔符——换版本不该顺带改路径写法。"""
    m = DEVICE_RE.match(s)
    if m:
        prefix = m.group(0)                    # 含尾部分隔符，如 'A:\' / 'TF1:/'
        sep = prefix[-1]
        return prefix + new_rel.replace('/', sep)
    if s.startswith(MMC_PREFIX):
        return MMC_PREFIX + new_rel
    if os.path.isabs(s):
        drive, _rest = os.path.splitdrive(s)
        if drive:
            sep = '\\' if '\\' in s else '/'
            return drive + sep + new_rel.replace('/', sep)
        return '/' + new_rel                   # /music/x.flac 这类按卡根算的写法
    sep = '\\' if '\\' in s else '/'
    full = os.path.join(card_root, new_rel.replace('/', os.sep))
    return norm_sep(os.path.relpath(full, m3u_dir), sep)


def replace_rels(path, card_root, mapping, backup=True):
    """把 m3u 里指定条目换成新路径（体检修复用）。mapping: {旧rel: 新rel}，
    都是相对卡根、'/' 分隔。只动命中的行，其余原样；编码与换行风格跟随原文件。
    新路径必须仍在卡内且文件存在，否则该条跳过并记入 skipped。"""
    lines, src_enc = read_any(path)
    try:
        with open(path, 'rb') as f:
            crlf = b'\r\n' in f.read(8192)
    except OSError:
        crlf = True
    m3u_dir = os.path.dirname(os.path.abspath(path))
    root = os.path.abspath(card_root)
    clean, skipped = {}, []
    for a0, b0 in (mapping or {}).items():
        a, b = _safe_card_rel(a0), _safe_card_rel(b0)
        if not a or not b:
            skipped.append({'from': str(a0), 'to': str(b0), 'err': '路径非法（只接受卡内相对路径）'})
            continue
        if not os.path.isfile(os.path.join(root, b.replace('/', os.sep))):
            skipped.append({'from': a, 'to': b, 'err': '新路径的文件不存在'})
            continue
        clean[a] = b
    out, changed, used = [], 0, set()
    for raw in lines:
        s = raw.rstrip('\r\n')
        if not s.strip() or s.lstrip().startswith('#'):
            out.append(s)
            continue
        tail = _line_tail(s, m3u_dir, root)
        key = tail.strip('/') if tail is not None else None
        if key is None or key not in clean:
            out.append(s)
            continue
        new = _rebuild_line(s, clean[key], m3u_dir, root)
        changed += int(new != s)
        used.add(key)
        out.append(new)
    for a in clean:
        if a not in used:
            skipped.append({'from': a, 'to': clean[a], 'err': '列表里没找到这一条'})
    result = {'path': path, 'changed': changed, 'skipped': skipped,
              'total': len([x for x in out if x.strip() and not x.lstrip().startswith('#')]),
              'src_encoding': src_enc}
    if changed:
        if backup:
            bak = path + '.bak'
            if not os.path.exists(bak):
                try:
                    with open(bak, 'wb') as f:
                        f.write(open(path, 'rb').read())
                    result['backup'] = bak
                except OSError:
                    pass
        write_text(path, out, src_enc, crlf)
        result['written'] = True
    else:
        result['written'] = False
    return result
