# -*- coding: utf-8 -*-
"""基础工具：自然排序、盘符与卷序列号、索引缓存、文本读写、系统对话框。"""
import ctypes
import hashlib
import json
import os
import re
import subprocess
import threading
import time

from config import CACHE_DIR, SKIP_DIRS, TAG_VER

_NUM_RE = re.compile(r'(\d+)')

# 索引缓存的读-改-写必须全程持这把锁：后台重读标签要跑几分钟，期间用户可能
# 清理查重/移动文件，两个「载入→改→落盘」交错就会互相覆盖（移走的条目被复活）。
# RLock：move_dirs 这类持锁函数内部还会调 _index_drop / save_cache。
CACHE_LOCK = threading.RLock()


def locked_cache(fn):
    """装饰器：整个函数的缓存/清单读-改-写持全局锁串行化。
    用装饰器而不是函数体内 with：这几个函数体太长，整体缩进容易改错。"""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        with CACHE_LOCK:
            return fn(*a, **kw)
    return wrapper


def is_junk_file(name):
    """macOS AppleDouble（._xxx）与系统缓存文件，不是真实内容。
    ._x.flac 会命中扩展名白名单被当成音频索引（固件解析 m3u 时也专门去 ._，
    见 m1s NOTES §18.4），扫描/清理/歌词枚举都要挡掉。"""
    return name.startswith('._') or name.lower() in ('thumbs.db', 'desktop.ini')


def skip_dir(name, parent='', dotted=True):
    """扫描/清理共用的目录排除。parent 用来识别 Android/data 这种嵌套路径——
    单看目录名 data 太普通，不能一律跳。dotted=False 给歌词枚举用：
    山灵的根歌词目录 .downpic 就是点开头，不能按点目录一律跳过。"""
    low = name.lower()
    if low in SKIP_DIRS or (dotted and name.startswith('.')):
        return True
    if low == 'data' and parent.lower() == 'android':
        return True
    return False

# ---------------------------------------------------------------- 基础工具
def natural_key(s):
    return [(0, int(t)) if t.isdigit() else (1, t.lower()) for t in _NUM_RE.split(s)]


def list_drives():
    out = []
    try:
        bits = ctypes.windll.kernel32.GetLogicalDrives()
    except Exception:
        bits = 0
    type_map = {1: '无效', 2: '可移动磁盘', 3: '本地磁盘', 4: '网络驱动器', 5: '光驱', 6: 'RAM 磁盘'}
    for i in range(26):
        if not (bits >> i & 1):
            continue
        root = '%s:\\' % chr(65 + i)
        try:
            dt = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
        except Exception:
            dt = 0
        label = ''
        serial = 0
        try:
            vol = ctypes.create_unicode_buffer(261)
            fs = ctypes.create_unicode_buffer(261)
            sn = ctypes.c_uint(0)
            ok = ctypes.windll.kernel32.GetVolumeInformationW(
                ctypes.c_wchar_p(root), vol, 256, ctypes.byref(sn), None, None, fs, 256)
            label = vol.value or ''
            if ok:
                serial = sn.value
        except Exception:
            pass
        free = total = 0
        if dt in (2, 3, 6):
            try:
                import shutil
                total, _used, free = shutil.disk_usage(root)
            except Exception:
                pass
        out.append({
            'letter': '%s:' % chr(65 + i), 'root': root,
            'type': type_map.get(dt, '未知'), 'label': label,
            'serial': '%08X' % serial if serial else '',
            'free_gb': round(free / (1024 ** 3), 1) if free else 0,
            'total_gb': round(total / (1024 ** 3), 1) if total else 0,
        })
    return out


def volume_id(path):
    """卷序列号随卡走、不随盘符变，用来认卡"""
    try:
        root = os.path.splitdrive(os.path.abspath(path))[0] + '\\'
        sn = ctypes.c_uint(0)
        fs = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root), None, 0, ctypes.byref(sn), None, None, fs, 256)
        if ok and sn.value:
            return 'V%08X' % sn.value
    except Exception:
        pass
    return 'P' + hashlib.md5(os.path.normcase(os.path.abspath(path)).encode('utf-8')).hexdigest()[:12]


def root_rel(root):
    d, rest = os.path.splitdrive(os.path.abspath(root))
    return rest.strip('\\/').replace('\\', '/')


def cache_file(root):
    vid = volume_id(root)
    rel = root_rel(root)
    key = vid if not rel else vid + '_' + hashlib.md5(os.path.normcase(rel).encode('utf-8')).hexdigest()[:8]
    return os.path.join(CACHE_DIR, key + '.json')


def load_cache(root):
    p = cache_file(root)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding='utf-8') as f:
            j = json.load(f)
        if not isinstance(j.get('files'), list):
            return None
        j['root'] = os.path.abspath(root)   # 盘符可能变了，以当前为准
        return j
    except Exception:
        return None


def save_cache(root, files, bad=0, tagver=None):
    """写缓存。tagver=None 表示「这次没重读标签」，沿用缓存里原来的版本号 ——
    校验索引、移动文件、清理空目录都不该把旧解析结果标成新版本，否则提示就失效了。
    只有整卡重建 / 重读标签才显式传 TAG_VER。"""
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        p = cache_file(root)
        if tagver is None:
            tagver = 0
            try:
                with open(p, encoding='utf-8') as f:
                    tagver = json.load(f).get('tagver') or 0
            except Exception:
                pass
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'root': os.path.abspath(root), 'vol': volume_id(root),
                       'ts': int(time.time()), 'bad': bad, 'tagver': tagver,
                       'files': files},
                      f, ensure_ascii=False)
        os.replace(tmp, p)
        return p
    except Exception:
        return None


def _sort_files(entries):
    entries.sort(key=lambda f: (natural_key(f['dir']),
                                natural_key((f.get('tag') or {}).get('title') or f['name'])))


def norm_sep(path, sep):
    p = path.replace('/', '\\')
    return p if sep == '\\' else p.replace('\\', '/')


def write_text(path, lines, encoding, crlf=True):
    data = ('\r\n' if crlf else '\n').join(lines) + ('\r\n' if crlf else '\n')
    with open(path, 'w', encoding=encoding, newline='') as f:
        f.write(data)
    return len(data.encode(encoding))


def read_any(path):
    """读取 m3u 文本，自动识别编码，返回 (行列表, 编码)"""
    raw = open(path, 'rb').read()
    # UTF-16 必须先看 BOM：它的字节流几乎总能被 gb18030「成功」解成乱码，
    # 落到下面的轮询就永远轮不到 utf-16（固件读 m3u 也是先认 UTF-16LE/BE，
    # 见 m1s NOTES §18.4）
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        try:
            return raw.decode('utf-16').splitlines(), 'utf-16'
        except UnicodeDecodeError:
            pass
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'cp932'):
        try:
            return raw.decode(enc).splitlines(), ('utf-8' if enc == 'utf-8-sig' else enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace').splitlines(), 'utf-8'


def pick_folder(initial=''):
    """调用系统原生「选择文件夹」对话框（PowerShell + WinForms）"""
    ps = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
        "$d.Description='选择目录';"
        "$d.ShowNewFolderButton=$true;"
        + ("$d.SelectedPath='%s';" % initial.replace("'", "''") if initial else '')
        + "if($d.ShowDialog() -eq 'OK'){[Console]::Write($d.SelectedPath)}"
    )
    try:
        p = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-STA', '-Command', ps],
            capture_output=True, timeout=180,
            creationflags=0x08000000)  # CREATE_NO_WINDOW
        out = p.stdout.decode('utf-8', 'replace').strip()
        return out if out and os.path.isdir(out) else ''
    except Exception:
        return ''
