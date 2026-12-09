# -*- coding: utf-8 -*-
"""
HiFi 播放器播放列表工具  (纯 Python 标准库，无第三方依赖)

功能一：勾选卡里的歌曲 -> 生成 m3u（设备路径 A:\\... / 相对路径 / 本机路径可选）
功能二：把已有 m3u 的盘符批量重写（A:\\ <-> 本机盘符 <-> 相对路径），自动备份

启动：双击 启动.bat，浏览器会自动打开 http://127.0.0.1:8765
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = 8765
HERE = (os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
        else os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(HERE, 'cache')
APP_VERSION = '1.2.1'
TAG_WORKERS = int(os.environ.get('M3U_WORKERS') or 8)
JOBS = {}
JOBS_LOCK = threading.Lock()

AUDIO_EXTS = {
    '.flac', '.mp3', '.wav', '.dsf', '.dff', '.ape', '.m4a', '.aac', '.ogg',
    '.opus', '.wma', '.aif', '.aiff', '.wv', '.tak', '.mka', '.mp4', '.m4b', '.alac',
}
SKIP_DIRS = {
    'system volume information', '$recycle.bin', 'recycled', 'found.000',
    '.trash', '.trashes', '.spotlight-v100', '.fseventsd',
    '_dupes_review', '_m3utest', '_inctest',
}
DRIVE_RE = re.compile(r'^([A-Za-z]):[\\/]')
_NUM_RE = re.compile(r'(\d+)')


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


# ---------------------------------------------------------------- 标签读取
# 只读文件头 / 尾部若干 KB，不解析音频数据。失败一律返回 {}，不影响扫描。
def _readb(path, n, off=0):
    with open(path, 'rb') as f:
        if off:
            f.seek(off)
        return f.read(n)


def _syncsafe(b):
    return ((b[0] & 0x7f) << 21) | ((b[1] & 0x7f) << 14) | ((b[2] & 0x7f) << 7) | (b[3] & 0x7f)


def _vorbis(body):
    d = {}
    try:
        vl = int.from_bytes(body[:4], 'little')
        q = 4 + vl
        n = int.from_bytes(body[q:q + 4], 'little')
        q += 4
        for _ in range(min(n, 300)):
            l = int.from_bytes(body[q:q + 4], 'little')
            q += 4
            if l <= 0 or q + l > len(body):
                break
            s = body[q:q + l].decode('utf-8', 'replace')
            q += l
            k, _, v = s.partition('=')
            d[k.upper()] = v
    except Exception:
        pass
    return d


def _norm(v, out=None):
    u = {str(k).upper(): (val or '') for k, val in (v or {}).items()}
    out = out or {}
    return {
        'title': (u.get('TITLE') or out.get('title') or '').strip(),
        'artist': (u.get('ARTIST') or u.get('ALBUMARTIST') or out.get('artist') or '').strip(),
        'album': (u.get('ALBUM') or out.get('album') or '').strip(),
        'track': (u.get('TRACKNUMBER') or u.get('TRACK') or out.get('track') or '').strip(),
    }


def _id3_text(b):
    if not b:
        return ''
    enc, p = b[0], b[1:]
    try:
        if enc == 0:
            s = _dec_legacy(p)      # 名义上是 latin-1，实际常是 GBK / Shift-JIS
        elif enc == 1:
            try:
                s = p.decode('utf-16')
            except UnicodeError:
                s = p.decode('utf-16-le', 'replace')
        elif enc == 2:
            s = p.decode('utf-16-be', 'replace')
        else:
            s = p.decode('utf-8', 'replace')
    except Exception:
        s = ''
    return s.strip('\x00 \t\r\n')


_ID3MAP = {b'TIT2': 'title', b'TPE1': 'artist', b'TALB': 'album', b'TRCK': 'track',
           b'TT2': 'title', b'TP1': 'artist', b'TAL': 'album', b'TRK': 'track'}


def _parse_id3(buf, v2_ver=None):
    """解析 ID3v2 缓冲（buf 从 'ID3' 开始）"""
    if buf[:3] != b'ID3' or len(buf) < 10:
        return {}
    ver = v2_ver or buf[3]
    size = _syncsafe(buf[6:10])
    body = buf[10:10 + size]
    hdr = 6 if ver == 2 else 10
    out, q = {}, 0
    while q + hdr <= len(body):
        fid = body[q:q + 3] if ver == 2 else body[q:q + 4]
        if not fid or fid[0] == 0:
            break
        if ver == 2:
            flen = int.from_bytes(body[q + 3:q + 6], 'big')
        else:
            flen = _syncsafe(body[q + 4:q + 8]) if ver == 4 else int.from_bytes(body[q + 4:q + 8], 'big')
        key = _ID3MAP.get(fid)
        if flen <= 0 or q + hdr + flen > len(body):
            break
        if key:
            out[key] = _id3_text(body[q + hdr:q + hdr + flen])
        q += hdr + flen
    return _norm(out)


def _tags_flac(path):
    """读 16KB 头解析；块链跨出缓冲区时按绝对偏移补读（大封面专辑必有）"""
    with open(path, 'rb') as f:
        base = 0                      # buf[0] 对应的文件绝对偏移
        buf = f.read(16384)
        id3 = {}
        # 有些工具会把 ID3v2 贴在 FLAC 前面（不符合规范，但确实存在）
        if buf[:3] == b'ID3' and len(buf) >= 10:
            id3 = _parse_id3(buf)
            skip = 10 + _syncsafe(buf[6:10]) + (10 if buf[5] & 0x10 else 0)
            f.seek(skip)
            base = skip
            buf = f.read(16384)
        if buf[:4] != b'fLaC':
            return id3

        def get(off, n):
            """保证 buf 从 base 起连续覆盖 [off, off+n)，返回该区间字节"""
            nonlocal buf, base
            st = off - base
            if st < 0 or st > len(buf):        # 前面的块太大，整段重定位
                f.seek(off)
                base, buf = off, f.read(max(n, 16384))
                st = 0
            if st + n > len(buf):              # 尾部不够，从 buf 末尾接着读
                f.seek(base + len(buf))
                buf += f.read(st + n - len(buf))
            return buf[st:st + n]

        off, out = 4, {}
        for _ in range(64):
            hdr = get(off, 4)
            if len(hdr) < 4:
                break
            last, typ = hdr[0] & 0x80, hdr[0] & 0x7f
            ln = int.from_bytes(hdr[1:4], 'big')
            if typ == 0 and ln >= 18:
                b = get(off + 4, ln)
                if len(b) >= 18:
                    sr = int.from_bytes(b[10:13], 'big') >> 4
                    total = ((b[13] & 0x0f) << 32) | int.from_bytes(b[14:18], 'big')
                    if sr and total:
                        out['dur'] = round(total / sr)
                if last:
                    break
                off += 4 + ln
                continue
            if typ == 4:
                body = get(off + 4, ln)
                r = _norm(_vorbis(body), out)
                if not r.get('title') and id3.get('title'):
                    r['title'] = id3['title']
                if not r.get('artist') and id3.get('artist'):
                    r['artist'] = id3['artist']
                if 'dur' in out:
                    r['dur'] = out['dur']
                return r
            off += 4 + ln
            if last:
                break
        if id3:
            r = _norm({k.upper(): v for k, v in id3.items() if v}, out)
            if out.get('dur'):
                r['dur'] = out['dur']
            return r
        return out


# 键 = (版本组, layer 原始位)，layer: 1=III 2=II 3=I
_MP3_BR = {
    (1, 1): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0),
    (2, 1): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
    (1, 2): (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 0),
    (2, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0),
    (1, 3): (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448, 0),
    (2, 3): (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256, 0),
}
_MP3_SR = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _dec_legacy(b):
    """ID3v1 没有编码声明：先 latin-1，出现乱码再试 GB18030 / Shift-JIS"""
    raw = b.split(b'\x00')[0]
    if not raw:
        return ''
    s = raw.decode('latin-1', 'replace').strip()
    if not _mojibake(s):
        return s
    best, score = s, _cjk(s)
    for enc in ('gb18030', 'shift_jis', 'cp1252'):
        try:
            t = raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
        if _cjk(t) > score:
            best, score = t, _cjk(t)
    return best


def _cjk(s):
    """全角假名/汉字算正向分，半角片假名（通常是乱码迹象）算负分"""
    n = sum(1 for c in s if '\u3040' <= c <= '\u30ff' or '\u4e00' <= c <= '\u9fff')
    n -= sum(1 for c in s if '\uff61' <= c <= '\uff9f')
    return n


def _mojibake(s):
    """粗略判断：latin-1 解出来的高位字符堆在一起通常是乱码"""
    if not s:
        return False
    hi = sum(1 for c in s if '\u0080' <= c <= '\u00ff')
    return hi >= 3 and _cjk(s) == 0


def _mp3_frame(buf, start=0):
    """扫出第一个合法 MPEG 帧头 -> (偏移, kbps, 采样率, 每帧样本, 帧长, 版本, 声道模式)"""
    i, n = max(0, start), len(buf) - 4
    while i < n:
        if buf[i] == 0xFF and (buf[i + 1] & 0xE0) == 0xE0:
            v = (buf[i + 1] >> 3) & 0x03          # 3=MPEG1 2=MPEG2 0=2.5
            lay = (buf[i + 1] >> 1) & 0x03        # 1=LayerIII
            if v != 1 and lay != 0:
                h = int.from_bytes(buf[i:i + 4], 'big')
                bri, sri = (h >> 12) & 0x0F, (h >> 10) & 0x03
                if bri and sri != 3:
                    key = (1 if v == 3 else 2, lay)
                    br = _MP3_BR[key][bri]
                    sr = _MP3_SR[v][sri]
                    pad = (h >> 9) & 1
                    if lay == 3:      # Layer I
                        spf, flen = 384, (12 * br * 1000 // sr + pad) * 4
                    elif lay == 2:    # Layer II
                        spf, flen = 1152, 144 * br * 1000 // sr + pad
                    else:             # Layer III
                        spf = 1152 if v == 3 else 576
                        flen = (144 if v == 3 else 72) * br * 1000 // sr + pad
                    return i, br, sr, spf, flen, v, (h >> 6) & 3
        i += 1
    return None


def _tags_mp3(path):
    head = _readb(path, 400 * 1024)
    out = _parse_id3(head)
    if not out.get('title'):
        try:
            sz = os.path.getsize(path)
            if sz > 128:
                tail = _readb(path, 128, sz - 128)
                if tail[:3] == b'TAG':
                    v1 = {
                        'title': _dec_legacy(tail[3:33]),
                        'artist': _dec_legacy(tail[33:63]),
                        'album': _dec_legacy(tail[63:93]),
                    }
                    out = _norm({k.upper(): v for k, v in v1.items() if v}, out)
        except Exception:
            pass
    if not out.get('title') or _mojibake(out.get('title', '')):
        try:
            a = _tags_ape(path)
            a.pop('dur', None)
            if a.get('title') and (not out.get('title') or _mojibake(out.get('title', ''))):
                out.update({k: v for k, v in a.items() if v})
        except Exception:
            pass

    # 时长：优先 Xing/Info/VBRI 帧数，其次按首帧位率估算 CBR
    try:
        start = 0
        if head[:3] == b'ID3' and len(head) >= 10:
            start = 10 + _syncsafe(head[6:10]) + (10 if head[5] & 0x10 else 0)
        # ID3 里可能塞了大封面（见过 748 KB 的），从标签之后单独读，别把帧头挤出去
        audio = head[start:] if start + 256 * 1024 <= len(head) else _readb(path, 256 * 1024, start)
        fr = _mp3_frame(audio, 0)
        if fr:
            off, br, sr, spf, flen, v, mode = fr
            side = (17 if mode == 3 else 32) if v == 3 else (9 if mode == 3 else 17)
            x = audio[off + 4 + side:off + 4 + side + 32]
            frames = 0
            if x[:4] in (b'Xing', b'Info') and int.from_bytes(x[4:8], 'big') & 1:
                frames = int.from_bytes(x[8:12], 'big')
            elif audio[off + 4 + 32:off + 4 + 36] == b'VBRI':
                frames = int.from_bytes(audio[off + 4 + 36:off + 4 + 40], 'big')
            if frames > 0:
                out['dur'] = round(frames * spf / sr)
            elif br:
                sz = os.path.getsize(path) - start - off
                try:
                    if _readb(path, 3, os.path.getsize(path) - 128) == b'TAG':
                        sz -= 128
                except Exception:
                    pass
                out['dur'] = round(max(0, sz) * 8 / (br * 1000))
    except Exception:
        pass
    return out


def _tags_wav(path):
    out = {}
    try:
        f = open(path, 'rb')
    except OSError:
        return {}
    with f:
        h = f.read(12)
        if h[:4] != b'RIFF' or h[8:12] != b'WAVE':
            return {}
        brate, data = 0, 0
        pos = 12
        # 顺序走完整条块链：data 之后可能还有 id3 / LIST（抓轨工具常见）
        for _ in range(64):
            f.seek(pos)
            h = f.read(8)
            if len(h) < 8:
                break
            cid, ln = h[:4], int.from_bytes(h[4:8], 'little')
            if cid == b'fmt ' and ln >= 16:
                b = f.read(min(ln, 64))
                if len(b) >= 16:
                    ch = int.from_bytes(b[2:4], 'little')
                    sr = int.from_bytes(b[4:8], 'little')
                    brate = int.from_bytes(b[8:12], 'little')
                    bits = int.from_bytes(b[14:16], 'little')
                    if not brate and ch and sr and bits:
                        brate = ch * sr * bits // 8
            elif cid == b'data':
                data = ln
            elif cid in (b'id3 ', b'ID3 '):
                t = _parse_id3(f.read(min(ln, 4 * 1024 * 1024)))
                for k, v in t.items():
                    if v and not out.get(k):
                        out[k] = v
            elif cid == b'LIST':
                blob = f.read(min(ln, 65536))
                if blob[:4] == b'INFO':
                    q = 4
                    while q + 8 <= len(blob):
                        k, vl = blob[q:q + 4], int.from_bytes(blob[q + 4:q + 8], 'little')
                        if vl <= 0:
                            break
                        val = blob[q + 8:q + 8 + vl].split(b'\x00')[0].decode('utf-8', 'replace').strip()
                        k = k.decode('latin-1')
                        if k == 'INAM' and val and not out.get('title'):
                            out['title'] = val
                        elif k == 'IART' and val and not out.get('artist'):
                            out['artist'] = val
                        elif k == 'IPRD' and val and not out.get('album'):
                            out['album'] = val
                        q += 8 + vl + (vl & 1)
            if ln <= 0:
                break
            pos += 8 + ln + (ln & 1)
        if brate:
            sz = os.path.getsize(path)
            if not data or data > sz:
                data = max(0, sz - 44)
            out['dur'] = round(data / brate)
        return out


def _tags_dsf(path):
    with open(path, 'rb') as f:
        h = f.read(92)
        if h[:4] != b'DSD ':
            return {}
        out = {}
        i = h.find(b'fmt ')
        if i >= 0 and len(h) >= i + 44:
            fs = int.from_bytes(h[i + 28:i + 32], 'little')
            ns = int.from_bytes(h[i + 36:i + 44], 'little')
            if fs and ns:
                out['dur'] = round(ns / fs)
        ptr = int.from_bytes(h[20:28], 'little')
        if not ptr:
            return out
        f.seek(ptr)
        t = _parse_id3(f.read(256 * 1024))
        if out.get('dur'):
            t['dur'] = out['dur']
        return t


def _tags_dff(path):
    """DSDIFF：时长靠 DSD 数据块大小换算（1bit/采样），标签在尾部 ID3"""
    out = {}
    try:
        sz = os.path.getsize(path)
        with open(path, 'rb') as f:
            h = f.read(16)
            if h[:4] != b'FRM8':
                return {}
            pos, fs, ch, dsd, dst = 16, 0, 0, 0, False
            for _ in range(24):
                f.seek(pos)
                c = f.read(12)
                if len(c) < 12:
                    break
                cid, ln = c[:4], int.from_bytes(c[4:12], 'big')
                if ln <= 0 or pos + 12 + ln > sz + 12:
                    break
                if cid == b'PROP':
                    blob = f.read(min(ln, 4096))
                    j = blob.find(b'FS  ')
                    if j >= 0:
                        fs = int.from_bytes(blob[j + 12:j + 16], 'big')
                    j = blob.find(b'CHNL')
                    if j >= 0:
                        ch = int.from_bytes(blob[j + 12:j + 14], 'big')
                    if blob.find(b'DST ') >= 0:
                        dst = True
                elif cid == b'DSD ':
                    dsd = ln
                    break
                pos += 12 + ln + (ln & 1)
            if fs and ch and dsd and not dst:
                out['dur'] = round(dsd * 8 / ch / fs)
    except OSError:
        pass
    n = min(512 * 1024, os.path.getsize(path))
    tail = _readb(path, n, os.path.getsize(path) - n)
    i = tail.rfind(b'ID3')
    while i >= 0:
        buf = tail[i:]
        if len(buf) > 10 and buf[3] in (2, 3, 4) and buf[4] == 0:
            t = _parse_id3(buf)
            if t.get('title'):
                if out.get('dur'):
                    t['dur'] = out['dur']
                return t
        i = tail.rfind(b'ID3', 0, i)
    return out


def _tags_ogg(path):
    b = _readb(path, 192 * 1024)
    i = b.find(b'\x03vorbis')
    if i < 0:
        return {}
    return _norm(_vorbis(b[i + 7:i + 7 + 120000]))


def _tags_ape(path):
    """Monkey's Audio：v3.98+ 的帧参数在 header[56:76]"""
    out = {}
    try:
        with open(path, 'rb') as f:
            h = f.read(76)
        if h[:4] == b'MAC ' and len(h) >= 32:
            ver = int.from_bytes(h[4:6], 'little')
            if ver >= 3980 and len(h) >= 76:
                bpf = int.from_bytes(h[56:60], 'little')
                fin = int.from_bytes(h[60:64], 'little')
                tf = int.from_bytes(h[64:68], 'little')
                sr = int.from_bytes(h[72:76], 'little')
            else:
                sr = int.from_bytes(h[12:16], 'little')
                tf = int.from_bytes(h[24:28], 'little')
                fin = int.from_bytes(h[28:32], 'little')
                lvl = int.from_bytes(h[6:8], 'little')
                if ver >= 3950:
                    bpf = 73728 * 4
                elif ver >= 3900 or (ver >= 3800 and lvl == 4):
                    bpf = 73728
                else:
                    bpf = 9216
            if sr and tf > 0 and bpf > 0:
                out['dur'] = round(((tf - 1) * bpf + fin) / sr)
    except OSError:
        pass

    sz = os.path.getsize(path)
    n = min(256 * 1024, sz)
    b = _readb(path, n, sz - n)
    i = b.rfind(b'APETAGEX')
    if i < 0 or i + 32 > len(b):
        return out
    items = int.from_bytes(b[i + 12:i + 16], 'little')
    q, d = i + 32, {}
    for _ in range(min(items, 200)):
        if q + 8 > len(b):
            break
        vl = int.from_bytes(b[q:q + 4], 'little')
        q += 8
        z = b.find(b'\x00', q, q + 255)
        if z < 0:
            break
        k = b[q:z].decode('utf-8', 'replace').upper()
        q = z + 1
        d[k] = b[q:q + vl].decode('utf-8', 'replace')
        q += vl
    t = _norm(d)
    if out.get('dur'):
        t['dur'] = out['dur']
    return t


def _tags_mp4(path):
    out = {}

    def grab(moov):
        if not out.get('dur'):
            i = moov.find(b'mvhd')
            if i >= 0:
                try:
                    if moov[i + 4] == 0:
                        ts = int.from_bytes(moov[i + 16:i + 20], 'big')
                        du = int.from_bytes(moov[i + 20:i + 24], 'big')
                    else:
                        ts = int.from_bytes(moov[i + 24:i + 28], 'big')
                        du = int.from_bytes(moov[i + 28:i + 36], 'big')
                    if ts and du:
                        out['dur'] = round(du / ts)
                except Exception:
                    pass
        for key, tag in (('title', b'\xa9nam'), ('artist', b'\xa9ART'), ('album', b'\xa9alb')):
            if out.get(key):
                continue
            i = moov.find(tag)
            if i < 0:
                continue
            p = moov.find(b'data', i, i + 512)
            if p < 0:
                continue
            try:
                sz = int.from_bytes(moov[p - 4:p], 'big')
                pl = moov[p + 12:p - 4 + sz]
                out[key] = (pl[2:].decode('utf-16', 'ignore') if pl[:2] == b'\xfe\xff'
                            else pl.decode('utf-8', 'ignore')).strip('\x00')
            except Exception:
                continue

    with open(path, 'rb') as f:
        pos = 0
        for _ in range(16):
            f.seek(pos)
            h = f.read(8)
            if len(h) < 8:
                break
            size = int.from_bytes(h[:4], 'big')
            typ = h[4:8]
            if size < 8:
                break
            if typ == b'moov':
                head = f.read(min(size - 8, 512 * 1024))
                grab(head)
                # 大封面（covr）常把 ©ART / ©alb 顶到 1MB 之外：先补读尾部，再全读兜底
                if (not out.get('title') or not out.get('artist')
                        or not out.get('album')) and size - 8 > len(head):
                    tail = min(size - 8, 512 * 1024)
                    f.seek(pos + 8 + (size - 8) - tail)
                    grab(f.read(tail))
                if (not out.get('title') or not out.get('artist')
                        or not out.get('album')) and 8 < size <= 16 * 1024 * 1024:
                    f.seek(pos + 8)
                    grab(f.read(size - 8))
                break
            pos += size
    return _norm({k.upper(): v for k, v in out.items()}) | (
        {'dur': out['dur']} if out.get('dur') else {})


def read_tags(path, strict=False):
    """strict=True 时把 OSError（文件损坏/读不到）抛出去，便于统计坏文件"""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == '.flac':
            return _tags_flac(path)
        if ext in ('.mp3',):
            return _tags_mp3(path)
        if ext in ('.wav',):
            return _tags_wav(path)
        if ext in ('.aif', '.aiff'):
            return _tags_mp3(path)
        if ext in ('.m4a', '.mp4', '.m4b', '.alac'):
            return _tags_mp4(path)
        if ext in ('.ogg', '.opus'):
            return _tags_ogg(path)
        if ext == '.dsf':
            return _tags_dsf(path)
        if ext == '.dff':
            return _tags_dff(path)
        if ext in ('.ape', '.wv', '.mka'):
            return _tags_ape(path)
    except OSError:
        if strict:
            raise
    except Exception:
        pass
    return {}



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


def save_cache(root, files, bad=0):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        p = cache_file(root)
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'root': os.path.abspath(root), 'vol': volume_id(root),
                       'ts': int(time.time()), 'bad': bad, 'files': files},
                      f, ensure_ascii=False)
        os.replace(tmp, p)
        return p
    except Exception:
        return None


# ---------------------------------------------------------------- 后台扫描任务
def _job_new(kind, root, sub):
    jid = '%d' % int(time.time() * 1000 % 100000000)
    job = {'id': jid, 'kind': kind, 'root': root, 'sub': sub,
           'phase': 'enum', 'found': 0, 'done': 0, 'total': 0, 'bad': 0,
           'current': '', 't0': time.time(), 't1': None, 'error': None,
           'cancel': False, 'files': [], 'added': 0}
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
        save_cache(root, merged, bad=bad)
        return len(entries) - len([f for f in old['files'] if f['rel'].startswith(pref)])
    save_cache(root, entries, bad=bad)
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


def norm_sep(path, sep):
    p = path.replace('/', '\\')
    return p if sep == '\\' else p.replace('\\', '/')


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


def write_text(path, lines, encoding, crlf=True):
    data = ('\r\n' if crlf else '\n').join(lines) + ('\r\n' if crlf else '\n')
    with open(path, 'w', encoding=encoding, newline='') as f:
        f.write(data)
    return len(data.encode(encoding))


def read_any(path):
    """读取 m3u 文本，自动识别编码，返回 (行列表, 编码)"""
    raw = open(path, 'rb').read()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'cp932'):
        try:
            return raw.decode(enc).splitlines(), ('utf-8' if enc == 'utf-8-sig' else enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace').splitlines(), 'utf-8'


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


# ---------------------------------------------------------------- HTTP 服务
# ================= 重复曲目检测 =================
DUP_BR = re.compile(r'[\(\（\[\【]([^\)）\]\】]*)[\)）\]\】]')
_ROMAN = re.compile(r'(?<![a-z])(x{0,3})(ix|iv|v?i{0,3})(?![a-z])')
_GSYM = re.compile(r'[△▽○●◎☆★♪♬♩※]')
_GKEY = re.compile(r'\b([a-g])\s?(major|minor|moll|dur)\b')
_CNUM = re.compile(r'第([一二三四五六七八九十]+)')

# 版本类别：命中即视为「同一首的不同版本」，不参与合并
DUP_VER_RULES = [
    ('remaster', ('remaster', 'remastered', 'remastering', 'リマスター', '重制', '重製')),
    ('offvocal', ('off vocal', 'off-vocal', 'offvocal', 'no lead', 'no-lead', 'ナシ',
                  'なし', 'アカペラ', 'アカペラアレンジ', 'acapella', 'a cappella', 'acappella',
                  'カラオケ', 'karaoke', '伴奏', 'オフボーカル', 'オフヴォーカル')), 
    ('instrumental', ('instrumental', 'inst.', 'inst ', 'インスト')),
    ('size', ('size', 'サイズ')),
    ('chorus', ('合唱', '独唱', 'ソロ', 'solo', 'デュエット', 'duet', 'chorus', 'コーラス',
                '全員', 'ユニット', 'all star')),
    ('other', ('ver', 'version', 'mix', 'remix', 'arrange', 'アレンジ', 'edit', 'cover',
               'カバー', 'live', 'acoustic', 'demo', '8bit', 'piano', '弾き語り', 'reprise',
               'リミックス', 'take', 'リテイク')),
]
DUP_SRC_KW = ('from ', '原曲', 'tvアニメ', 'アニメ', '主題歌', '主题歌', 'より', 'ost',
              'サントラ', 'original cover', '収録', 'オープニング', 'エンディング', 'ed ', 'op ')

DUP_OPTS_DEFAULT = {
    'diff_artist': False,        # 同名同长但歌手不同 → 列进「疑似」
    'same_artist_diff_dur': True,  # 同歌手同名但时长不同 → 列进「版本」
    'remaster': True,
    'offvocal': True,
    'instrumental': True,
    'size': True,
    'chorus': True,
    'other': True,
    'merge_alias': True,         # 括号=译名 → 视为同一首
    'drop_source': True,         # 括号=来源说明 → 当噪音
    'merge_case': True,          # 大小写/标点/全半角差异 → 视为同名
    'merge_artist': True,        # 歌手标签多值/译名 → 视为同一歌手
}


def _dnorm(s):
    import unicodedata
    s = unicodedata.normalize('NFKC', s or '').casefold()
    return re.sub(r'\s+', ' ', s).strip()


ART_STOP = {'cv', 'feat', 'ft', 'from', 'the', 'and', 'with', 'various', 'artists',
            'unknown', 'va', 'star', 'stars'}


def _art_tokens(s):
    """歌手串 -> 名字集合。多值分隔符不统一（, ; / 、 & ×），括号里常有译名/声优"""
    t = _dnorm(s)
    t = DUP_BR.sub(lambda m: '\x00' + m.group(1) + '\x00', t)   # 括号内容也算名字（译名/声优）
    t = re.sub(r'(?<![a-z])(cv|from|feat|ft|with|the)(?![a-z])\.?\s*[:：]?', ' ', t)
    toks = set()
    for unit in re.split(r'[;,\u3001&\u00d7|\x00]+', t):          # 顿号、&、×、括号
        unit = unit.replace('\u30fb', '').replace('\uff65', '')   # 中点属于日文名字，不算分隔
        unit = re.sub(r'[^0-9a-z\u3040-\u30ff\u4e00-\u9fff ]+', ' ', unit).strip()
        if not unit:
            continue
        whole = unit.replace(' ', '')
        if len(whole) >= 2:
            toks.add(whole)
        for w in unit.split():
            if len(w) >= 2 and w not in ART_STOP:
                toks.add(w)
    return frozenset(toks)


_KW_CACHE = {}


def _kw_hit(kw, text):
    """拉丁词按词边界比对（believe 不该命中 live，forever 不该命中 ver）；中日文才用子串"""
    if not re.search(r'[a-z]', kw):
        return kw in text
    r = _KW_CACHE.get(kw)
    if r is None:
        body = re.escape(kw).replace(r'\ ', r'[\s._\-]*')
        r = re.compile(r'(?<![a-z0-9])' + body + r'(?![a-z])')
        _KW_CACHE[kw] = r
    return bool(r.search(text))


def _br_class(b, base):
    nb = _dnorm(b)
    for cls, kws in DUP_VER_RULES:
        for kw in kws:
            if _kw_hit(kw, nb):
                return cls, kw.replace(' ', '')
    if any(k in nb for k in DUP_SRC_KW):
        return 'source', ''
    hanz = re.search(r'[\u4e00-\u9fff]', b)
    kana = re.search(r'[\u3040-\u30ff]', b)
    latin = re.search(r'[A-Za-z]', b)
    has_digit = re.search(r'\d', b)
    base_kana = re.search(r'[\u3040-\u30ff]', base)
    base_hanz = re.search(r'[\u4e00-\u9fff]', base)
    base_latin = re.search(r'[A-Za-z]', base)
    if not has_digit:
        if hanz and not latin and not kana:                     # (千本樱)
            if base_kana or base_hanz:
                return 'alias', ''
        if latin and not hanz and not kana and len(b) <= 20:    # (Initial)
            if base_kana or base_hanz:
                return 'alias', ''
    return 'content', ''


DUP_DASH = re.compile(r'[-–—~～]\s*([^-–—~～]{1,26}?)\s*[-–—~～]')


def _dup_parts(title, opts):
    t = _dnorm(title)
    base = t
    sig, disc, alias, content = set(), set(), [], []
    for m in DUP_BR.finditer(t):
        inner = m.group(1)
        cls, kw = _br_class(inner, DUP_BR.sub(' ', t))
        if cls in ('remaster', 'offvocal', 'instrumental', 'size', 'chorus', 'other'):
            if opts.get(cls, True):
                sig.add((cls, kw))
            else:
                content.append(_dnorm(inner))
        elif cls == 'source':
            if not opts.get('drop_source', True):
                content.append(_dnorm(inner))
        elif cls == 'alias':
            if opts.get('merge_alias', True):
                alias.append(_dnorm(inner))
            else:
                content.append(_dnorm(inner))
        else:
            content.append(_dnorm(inner))
    body = t
    for m in DUP_DASH.finditer(t):
        cls, kw = _br_class(m.group(1), DUP_BR.sub(' ', t))
        if cls in ('remaster', 'offvocal', 'instrumental', 'size', 'chorus', 'other'):
            if opts.get(cls, True):
                sig.add((cls, kw))
                body = body.replace(m.group(0), ' ')
            else:
                content.append(_dnorm(m.group(1)))
    base = DUP_BR.sub(' ', body)
    if opts.get('merge_alias', True):
        for a in alias:
            if a and a in base:                                   # 括号里的译名已在主体里
                pass
    def key(x):
        x = re.sub(r'[\-–—_\.,!?\'"`~:;；、·/\\|。，．・（）「」『』〈〉《》【】〔〕…‥]+', '', x)
        return re.sub(r'\s+', '', x)
    bk = key(base)
    d = set()
    for x in re.findall(r'\d+', t):
        d.add('n:' + x)
    for m in _ROMAN.finditer(t):
        if m.group(0):
            d.add('r:' + m.group(0))
    d |= {'c:' + x for x in _CNUM.findall(t)}
    for a, b in _GKEY.findall(t):
        d.add('k:' + a + b)
    d |= {'s:' + x for x in _GSYM.findall(t)}
    for c in content:
        if c:
            d.add('b:' + key(c))
    if not opts.get('merge_case', True):
        d.add('x:' + t)
    return {'base': bk, 'sig': frozenset(sig), 'disc': frozenset(d)}


def _split_artist(arr):
    """按歌手把同一个标题桶拆开：翻唱/异曲同名不应互相牵连"""
    known = [r for r in arr if r['atoks']]
    unknown = [r for r in arr if not r['atoks']]
    if not known:
        return [arr]
    out = []
    for r in known:
        placed = False
        for g in out:
            if g[0]['atoks'] & r['atoks']:
                g.append(r); placed = True; break
        if not placed:
            out.append([r])
    if unknown:
        out[-1].extend(unknown)
    return out


def _cluster_dur(arr, tol=2.0):
    """按时长聚：同组内允许 ±2s 或 2%（两版母带常有 1~3s 差）"""
    out = []
    for r in sorted(arr, key=lambda x: x['dur'] or 0):
        placed = False
        for g in out:
            ref = g[0]['dur'] or 0
            if ref and r['dur'] and abs(r['dur'] - ref) <= max(tol, ref * 0.02):
                g.append(r); placed = True; break
        if not placed:
            out.append([r])
    return out


def find_duplicates(root, opts=None):
    o = dict(DUP_OPTS_DEFAULT)
    o.update({k: bool(v) for k, v in (opts or {}).items() if k in DUP_OPTS_DEFAULT})
    c = load_cache(root)
    if not c:
        return {'error': '还没有索引，先扫描一次'}
    recs, skipped = [], 0
    for f in c['files']:
        if f['size'] <= 0:
            skipped += 1
            continue
        tag = f.get('tag') or {}
        t = (tag.get('title') or '').strip()
        from_name = False
        if not t:
            t = os.path.splitext(f['name'])[0]
            t = re.sub(r'^\s*\d{1,3}\s*[\.\-_、:：]\s*', '', t)
            from_name = True
        p = _dup_parts(t, o)
        if not p['base']:
            continue
        recs.append({
            'rel': f['rel'], 'name': f['name'], 'dir': f['dir'], 'ext': f['ext'],
            'size': f['size'], 'title': t, 'from_name': from_name,
            'artist': (tag.get('artist') or '').strip(),
            'album': (tag.get('album') or '').strip(),
            'dur': tag.get('dur') or 0,
            'base': p['base'], 'sig': p['sig'], 'disc': p['disc'],
            'orig': 0 if p['sig'] else 1,
            'atoks': (_art_tokens(tag.get('artist') or '') if o['merge_artist']
                      else (frozenset([_dnorm(tag.get('artist'))]) if tag.get('artist') else frozenset())),
        })

    buckets = {}
    for r in recs:
        buckets.setdefault((r['base'], r['disc']), []).append(r)

    ext_rank = {'.dsf': 5, '.dff': 5, '.flac': 4, '.wav': 3, '.ape': 3, '.m4a': 2, '.mp3': 1}
    def better(a, b):
        if a.get('orig', 0) != b.get('orig', 0):
            return a if a.get('orig', 0) > b.get('orig', 0) else b
        ra, rb = ext_rank.get('.' + a['ext'].lower(), 0), ext_rank.get('.' + b['ext'].lower(), 0)
        if ra != rb:
            return a if ra > rb else b
        if (a['dur'] or 0) != (b['dur'] or 0):
            return a if (a['dur'] or 0) > (b['dur'] or 0) else b
        return a if a['size'] > b['size'] else b

    def item_of(r):
        return {k: r[k] for k in ('rel', 'name', 'dir', 'ext', 'size', 'title', 'artist',
                                  'album', 'dur', 'from_name', 'orig')}

    groups, seen = [], set()

    def emit(prefix, tier, why, arr):
        key = (prefix,) + tuple(sorted(r['rel'] for r in arr))
        if key in seen:
            return
        seen.add(key)
        groups.append({'tier': tier, 'reason': why, 'items': [item_of(r) for r in arr]})

    def tier_of(arr):
        toks = [r['atoks'] for r in arr if r['atoks']]
        if not toks:
            return 'confirm', '同名同长（无歌手标签）'
        common = set.intersection(*[set(t) for t in toks])
        if common:
            return 'confirm', '同名同长同歌手'
        if len(toks) < len(arr):
            return 'confirm', '同名同长（部分无歌手）'
        return ('suspect', '同名同长·歌手不同') if o['diff_artist'] else (None, '')

    for _, items in buckets.items():
        if len(items) < 2:
            continue
        bysig = {}
        for it in items:
            bysig.setdefault(it['sig'], []).append(it)
        reps, reasons = [], []
        for sig, arr in bysig.items():
            # 同一时长桶：先看是不是同一歌手
            for g in _cluster_dur(arr):
                if len(g) < 2:
                    continue
                parts = _split_artist(g)
                if len(parts) == 1:
                    emit('c', 'confirm', tier_of(g)[1] or '同名同长', g)
                    continue
                for part in parts:
                    if len(part) >= 2:
                        emit('c', 'confirm', '同名同长同歌手', part)
                if o['diff_artist']:
                    emit('s', 'suspect', '同名同长·歌手不同',
                         [max(part, key=lambda x: x['size']) for part in parts])
            # 同一歌手、同一版本但时长不同 → 版本
            if o['same_artist_diff_dur']:
                for acl in _split_artist(arr):
                    dg = _cluster_dur(acl)
                    if len(dg) > 1:
                        emit('v', 'version', '同名·时长不同',
                             [max(g, key=lambda x: x['size']) for g in dg])
            reps.append(max(arr, key=lambda x: x['size']))
            for cls, kw in sig:
                if kw:
                    reasons.append(kw)
        if len(bysig) > 1:
            emit('m', 'version', '版本：' + (' / '.join(sorted(set(reasons))) or '多版本'), reps)

    order = {'confirm': 0, 'version': 1, 'suspect': 2}
    groups.sort(key=lambda g: (order.get(g['tier'], 3), -len(g['items']), -sum(i['size'] for i in g['items'])))
    for g in groups:
        keep = g['items'][0]
        for it in g['items']:
            keep = better(keep, it)
        g['keep'] = keep['rel']
        origs = [i for i in g['items'] if i.get('orig')]
        g['title'] = (origs[0] if origs else g['items'][0])['title']
        g['saved'] = sum(i['size'] for i in g['items']) - keep['size']
    stat = {
        'files': len(recs), 'groups': len(groups),
        'confirm': sum(1 for g in groups if g['tier'] == 'confirm'),
        'version': sum(1 for g in groups if g['tier'] == 'version'),
        'suspect': sum(1 for g in groups if g['tier'] == 'suspect'),
        'dup_files': sum(len(g['items']) - 1 for g in groups),
        'saved': sum(g['saved'] for g in groups),
        'skipped': skipped,
    }
    return {'groups': groups, 'stat': stat, 'opts': o}


REVIEW_DIR = '_dupes_review'


def _manifest_path(root):
    return os.path.join(os.path.abspath(root), REVIEW_DIR, '_manifest.json')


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


def _review_files(root):
    """复核区里所有音频文件（相对卡根的路径，用 / 分隔）"""
    base = os.path.abspath(root)
    rd = os.path.join(base, REVIEW_DIR)
    out = []
    for dp, dn, fn in os.walk(rd):
        for f in fn:
            if f == '_manifest.json' or os.path.splitext(f)[1].lower() not in AUDIO_EXTS:
                continue
            full = os.path.join(dp, f)
            out.append(os.path.relpath(full, base).replace(os.sep, '/'))
    return out


def move_dupes(root, rels, dest=REVIEW_DIR):
    base = os.path.abspath(root)
    moved, errs = [], []
    man = _load_manifest(root)
    for rel in rels or []:
        src = os.path.join(base, rel.replace('/', os.sep))
        if not os.path.isfile(src):
            errs.append({'rel': rel, 'err': '文件不存在'})
            continue
        dst = os.path.join(base, dest, rel.replace('/', os.sep))
        stem, ext = os.path.splitext(dst)
        n = 1
        while os.path.exists(dst):
            dst = '%s(%d)%s' % (stem, n, ext)
            n += 1
        try:
            size = os.path.getsize(src)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            moved.append(rel)
            man.append({'rel': rel,
                        'dest': os.path.relpath(dst, base).replace(os.sep, '/'),
                        'size': size, 'ts': int(time.time())})
        except OSError as e:
            errs.append({'rel': rel, 'err': str(e)})
    if moved:
        _save_manifest(root, man)
        c = load_cache(root)
        if c:
            gone = set(moved)
            c['files'] = [f for f in c['files'] if f['rel'] not in gone]
            save_cache(root, c['files'], bad=c.get('bad', 0))
    return {'moved': moved, 'errors': errs, 'dest': dest}


def review_stat(root):
    files = _review_files(root)
    total = 0
    base = os.path.abspath(root)
    for rel in files:
        try:
            total += os.path.getsize(os.path.join(base, rel.replace('/', os.sep)))
        except OSError:
            pass
    return {'count': len(files), 'size': total, 'dir': REVIEW_DIR}


def restore_dupes(root, dests=None):
    """把复核区里的文件按原路径搬回去；目标已存在则不覆盖，列为冲突"""
    base = os.path.abspath(root)
    man = _load_manifest(root)
    by_dest = {m.get('dest'): m for m in man if m.get('dest')}
    todo = [d for d in (dests or []) if d] or _review_files(root)
    restored, conflicts, missing = [], [], []
    done_dest = set()
    for dest in todo:
        src = os.path.join(base, dest.replace('/', os.sep))
        if not os.path.isfile(src):
            missing.append(dest)
            continue
        rel = (by_dest.get(dest) or {}).get('rel')
        if not rel:
            rel = dest[len(REVIEW_DIR) + 1:] if dest.startswith(REVIEW_DIR + '/') else dest
        target = os.path.join(base, rel.replace('/', os.sep))
        if os.path.exists(target):
            conflicts.append({'dest': dest, 'rel': rel, 'err': '原位置已有文件，未覆盖'})
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(src, target)
            restored.append(rel)
            done_dest.add(dest)
        except OSError as e:
            conflicts.append({'dest': dest, 'rel': rel, 'err': str(e)})
    # 清理清单与空目录
    if restored:
        left = [m for m in man if m.get('dest') not in done_dest]
        if left:
            _save_manifest(root, left)
        else:
            try:
                os.remove(_manifest_path(root))
            except OSError:
                pass
        rd = os.path.join(base, REVIEW_DIR)
        stuck = []
        for _ in range(4):                 # Windows 偶尔会短暂占用目录，重试几次
            stuck = []
            for dp, dn, fn in os.walk(rd, topdown=False):
                if dp == rd:
                    continue
                try:
                    os.rmdir(dp)           # 只删空目录
                except OSError as e:
                    stuck.append((os.path.relpath(dp, base), e.strerror))
            if not stuck:
                break
            time.sleep(0.25)
        try:
            os.rmdir(rd)
        except OSError as e:
            if stuck:
                stuck.append(('_dupes_review', e.strerror))
        # 回填索引：重新读这些文件的标签，不整盘重扫
        c = load_cache(root)
        if c:
            have = {f['rel'] for f in c['files']}
            add = []
            for rel in restored:
                if rel in have:
                    continue
                full = os.path.join(base, rel.replace('/', os.sep))
                try:
                    tag = read_tags(full)
                except Exception:
                    tag = {}
                add.append({'rel': rel, 'name': os.path.basename(rel),
                            'dir': os.path.dirname(rel), 'size': os.path.getsize(full),
                            'ext': os.path.splitext(rel)[1][1:].lower(), 'tag': tag})
            c['files'] = c['files'] + add
            _sort_files(c['files'])
            save_cache(root, c['files'], bad=c.get('bad', 0))
    return {'restored': restored, 'conflicts': conflicts, 'missing': missing,
            'left': len(_review_files(root)), 'stuck': stuck if restored else []}


class Handler(BaseHTTPRequestHandler):

    server_version = 'M3UTool/1.0'

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ('/', '/index.html'):
            self._send(200, HTML.replace('__VER__', APP_VERSION), 'text/html; charset=utf-8')
        elif path == '/api/drives':
            self._json({'drives': list_drives()})
        else:
            self._send(404, 'not found', 'text/plain; charset=utf-8')

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            self._json(self.route(urlparse(self.path).path, data))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._json({'error': '%s: %s' % (type(e).__name__, e)}, 500)

    # -- 业务路由
    def route(self, path, d):
        if path == '/api/drives':
            return {'drives': list_drives()}

        if path == '/api/scan':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            c = load_cache(root)
            if not c:
                return {'cached': False, 'count': 0, 'files': []}
            files = c['files']
            return {'root': os.path.abspath(root), 'files': files, 'count': len(files),
                    'cached': True, 'ts': c.get('ts'), 'vol': c.get('vol', ''),
                    'tagged': sum(1 for f in files if (f.get('tag') or {}).get('title')),
                    'timed': sum(1 for f in files if (f.get('tag') or {}).get('dur')),
                    'bad': c.get('bad', 0)}

        if path == '/api/scan_start':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            sub = (d.get('sub') or '').replace('\\', '/').strip('/')
            job = _job_new('scan', os.path.abspath(root), sub)
            threading.Thread(
                target=_scan_worker,
                args=(job, int(d.get('workers') or TAG_WORKERS), bool(d.get('tags', True))),
                daemon=True).start()
            return {'job': job['id']}

        if path == '/api/repair_tags':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            job = _job_new('repair', os.path.abspath(root), '')
            threading.Thread(target=_repair_worker,
                             args=(job, int(d.get('workers') or TAG_WORKERS)),
                             daemon=True).start()
            return {'job': job['id']}

        if path == '/api/scan_status':
            job = JOBS.get(d.get('id') or '')
            if not job:
                return {'error': '任务不存在或已结束'}
            return {'id': job['id'], 'kind': job['kind'], 'phase': job['phase'],
                    'found': job['found'],
                    'done': job['done'], 'total': job['total'], 'bad': job['bad'],
                    'current': job['current'],
                    'elapsed': round((job['t1'] or time.time()) - job['t0'], 1),
                    'count': len(job['files']), 'added': job['added'],
                    'error': job['error']}

        if path == '/api/scan_cancel':
            job = JOBS.get(d.get('id') or '')
            if job:
                job['cancel'] = True
            return {'ok': True}

        if path == '/api/cache_clear':
            root = d.get('root') or ''
            p = cache_file(root)
            try:
                if os.path.isfile(p):
                    os.remove(p)
                return {'ok': True}
            except Exception as e:
                return {'error': str(e)}

        if path == '/api/dupes':
            return find_duplicates(d.get('root') or '', d.get('opts') or {})

        if path == '/api/dupes_review':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return review_stat(root)

        if path == '/api/dupes_restore':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            return restore_dupes(root, d.get('dests') or None)

        if path == '/api/dupes_move':
            root = os.path.abspath(d.get('root') or '')
            if not root or not os.path.isdir(root):
                return {'error': '卡根目录无效'}
            rels = [str(x) for x in (d.get('rels') or []) if x]
            if not rels:
                return {'error': '没勾选文件'}
            return move_dupes(root, rels, d.get('dest') or '_dupes_review')

        if path == '/api/find_m3u':
            root = d.get('root') or ''
            if not os.path.isdir(root):
                return {'error': '目录不存在：%s' % root}
            items = find_m3u(root)
            return {'items': items, 'count': len(items)}

        if path == '/api/save':
            root = os.path.abspath(d.get('root') or '')
            rels = d.get('rels') or []
            d['sep'] = (d.get('sep') or '\\')[0]
            if not os.path.isdir(root) or not rels:
                return {'error': '缺少卡根目录或歌曲列表'}
            out_dir = d.get('out_dir') or ''
            out_dir = os.path.normpath(out_dir if out_dir else root)
            if not os.path.isabs(out_dir):
                out_dir = os.path.join(root, out_dir)
            os.makedirs(out_dir, exist_ok=True)
            name = (d.get('name') or 'Playlist1').strip()
            ext = d.get('ext') or '.m3u'
            if not name.lower().endswith(('.m3u', '.m3u8')):
                name += ext
            target = os.path.join(out_dir, name)
            lines, warns = build_lines(
                rels, root, out_dir, d.get('mode', 'device'), d.get('prefix', 'A:'),
                d.get('sep', '\\'), d.get('header', 'none'))
            if d.get('dry_run'):
                return {'lines': lines[:400], 'warns': warns, 'target': target,
                        'count': len(rels)}
            size = write_text(target, lines, d.get('encoding', 'utf-8'),
                              bool(d.get('crlf', True)))
            return {'ok': True, 'path': target, 'count': len(rels),
                    'bytes': size, 'warns': warns, 'preview': lines[:6]}

        if path == '/api/rewrite':
            paths = d.get('paths') or []
            card_root = d.get('card_root') or ''
            dry = bool(d.get('dry_run'))
            results = []
            for p in paths:
                if not os.path.isfile(p):
                    results.append({'path': p, 'error': '文件不存在'})
                    continue
                if dry:
                    lines, enc = read_any(p)
                    tmp = rewrite_one_preview(p, lines, card_root,
                                              d.get('mode', 'device'), d.get('prefix', 'A:'),
                                              d.get('sep', '\\'))
                    results.append(tmp)
                else:
                    results.append(rewrite_one(
                        p, card_root, d.get('mode', 'device'), d.get('prefix', 'A:'),
                        d.get('sep', '\\'), d.get('encoding', 'utf-8'),
                        bool(d.get('backup', True))))
            return {'results': results}

        if path == '/api/pick_folder':
            return {'path': pick_folder(d.get('initial') or '')}

        if path == '/api/reveal':
            p = d.get('path') or ''
            try:
                if os.path.exists(p):
                    subprocess.Popen(['explorer', '/select,', os.path.normpath(p)])
                    return {'ok': True}
            except Exception as e:
                return {'error': str(e)}
            return {'error': '不存在'}

        return {'error': 'unknown api'}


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


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>HiFi 播放列表工具</title>
<style>
:root{
  --bg:#12141a; --panel:#191c24; --panel2:#1f232d; --line:#2b3040;
  --fg:#e6e9f0; --dim:#8b93a7; --acc:#4c8dff; --acc2:#3ad29f; --warn:#ffb020; --danger:#ff5d5d;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
  font:13px/1.5 "Microsoft YaHei UI","Segoe UI",system-ui,sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
header{padding:10px 14px;border-bottom:1px solid var(--line);display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:var(--panel)}
h1{font-size:15px;margin:0 10px 0 0;font-weight:600;letter-spacing:.5px}
h1 span{color:var(--acc)}
.tabs{display:flex;gap:2px;padding:0 14px;background:var(--panel);border-bottom:1px solid var(--line)}
.prog{height:24px;position:relative;background:#0f1218;border-bottom:1px solid var(--line);overflow:hidden;flex:none}
.progfill{position:absolute;left:0;top:0;bottom:0;width:0;background:linear-gradient(90deg,#274a78,#4c8dff);transition:width .35s ease}
#progtxt{position:relative;display:block;padding:0 12px;font-size:11px;line-height:24px;color:#dfe8ff;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-shadow:0 1px 2px #0008}
.badmark{color:#ff6b6b;font-size:10px;border:1px solid #ff6b6b55;border-radius:3px;padding:0 3px;margin-left:4px;flex:none}
.tab{padding:8px 16px;cursor:pointer;color:var(--dim);border-bottom:2px solid transparent;font-size:13px}
.tab.on{color:var(--fg);border-bottom-color:var(--acc)}
.wrap{flex:1;display:flex;min-height:0}
.page{flex:1;display:none;flex-direction:column;min-height:0}
.page.on{display:flex}
.split{flex:1;display:flex;min-height:0}
.col{display:flex;flex-direction:column;min-width:0;min-height:0}
.col.left{flex:1.15;border-right:1px solid var(--line)}
.col.right{flex:1;background:var(--panel)}
.bar{padding:8px 10px;display:flex;gap:6px;align-items:center;flex-wrap:wrap;border-bottom:1px solid var(--line)}
input,select,button{font-family:inherit;font-size:12px;color:var(--fg);background:var(--panel2);
  border:1px solid var(--line);border-radius:5px;padding:5px 8px;outline:none}
input:focus,select:focus{border-color:var(--acc)}
input[type=text]{min-width:0}
button{cursor:pointer;white-space:nowrap}
button:hover{border-color:#3d465e;background:#252a36}
button.pri{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600}
button.pri:hover{background:#5f9bff}
button.ghost{background:transparent}
button:disabled{opacity:.4;cursor:not-allowed}
.list{flex:1;overflow:auto;min-height:0}
.row{display:flex;gap:8px;align-items:center;padding:4px 10px;cursor:pointer;border-bottom:1px solid #1d2129}
.row:hover{background:#20252f}
.row.sel{background:#233050}
.row input[type=checkbox]{accent-color:var(--acc);margin:0;flex:none}
.row .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .dr{color:var(--dim);font-size:11px;max-width:42%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:right}
.row .sz{color:#6f7891;font-size:11px;width:56px;text-align:right;flex:none}
.row .sb{color:var(--dim);font-size:11px;max-width:44%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.dim2{color:#6f7891;font-size:11px}
.plrow{display:flex;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid #1d2129;cursor:grab}
.plrow:hover{background:#20252f}
.plrow.drag{opacity:.35}
.plrow.over{border-top:2px solid var(--acc)}
.plrow .idx{color:var(--dim);width:26px;font-size:11px;flex:none;text-align:right}
.plrow .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plrow .x{opacity:.5;padding:0 4px;background:none;border:none;color:var(--danger);font-size:14px}
.plrow .x:hover{opacity:1}
.empty{padding:24px;color:var(--dim);text-align:center;font-size:12px}
footer{border-top:1px solid var(--line);background:var(--panel);padding:8px 10px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.tag{font-size:11px;color:var(--dim);padding:2px 6px;border:1px solid var(--line);border-radius:4px}
.badge{font-size:11px;padding:1px 6px;border-radius:10px;background:#233050;color:#9dc0ff}
pre{margin:0;padding:8px 10px;background:#0d0f14;border-top:1px solid var(--line);
  font:11px/1.55 Consolas,"Cascadia Mono",monospace;color:#a9b4cc;height:118px;flex:none;overflow:auto;white-space:pre-wrap;word-break:break-all}
.toast{position:fixed;right:16px;bottom:16px;background:#22303f;border:1px solid #35526e;
  color:#dff0ff;padding:9px 14px;border-radius:6px;box-shadow:0 6px 24px #0008;opacity:0;transition:.2s;font-size:12px;max-width:520px}
.toast.on{opacity:1}
.cfg{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 10px;border-bottom:1px solid var(--line);background:#151821}
.cfg label{color:var(--dim);font-size:11px}
.hint{color:#6f7891;font-size:11px;padding:0 10px 8px}
.ver{font-size:11px;color:#6f7891;font-weight:400;margin-left:2px}
.kbd{background:#262b36;padding:0 4px;border-radius:3px;border:1px solid #333a4a;font-size:11px}

.dgroup{border:1px solid var(--line);border-radius:8px;margin:8px 0;background:#171b23;overflow:hidden}
.dghead{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#1b2029;border-bottom:1px solid var(--line);cursor:pointer}
.dgtitle{font-weight:600;color:#e6ecf7;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:380px}
.dgnote{color:#7f8aa3;font-size:11px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip{font-size:10px;padding:2px 7px;border-radius:9px;flex:none;font-weight:600}
.chip.confirm{background:#173d28;color:#6ee7a0;border:1px solid #235c3c}
.chip.version{background:#3b3217;color:#e8c46a;border:1px solid #6a5a24}
.chip.suspect{background:#3a2136;color:#e79ad4;border:1px solid #6b3a60}
.dbody{display:none;padding:4px 0}
.dgroup.open .dbody{display:block}
.ditem{display:flex;align-items:center;gap:8px;padding:5px 10px;font-size:12px;border-top:1px solid #1d222c}
.ditem:first-child{border-top:0}
.ditem .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#cfd8e8}
.ditem .ar{width:132px;color:#8e9ab3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem .al{width:132px;color:#79859c;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem .me{width:58px;color:#7f8aa3;text-align:right;flex:none}
.ditem .sz{width:62px;color:#6f7891;text-align:right;flex:none}
.ditem .ex{width:32px;color:#6f7891;flex:none}
.ditem .dr{width:112px;color:#5f6a80;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem.keep{background:#16281f}
.keepbadge{font-size:10px;color:#6ee7a0;border:1px solid #235c3c;border-radius:8px;padding:0 6px;flex:none}
.dopts{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:2px 16px;padding:8px 12px;border-bottom:1px solid var(--line);background:var(--panel)}
.dopts label{font-size:12px;color:#a9b4cc;display:flex;align-items:flex-start;gap:6px;line-height:1.45;padding:2px 0}
.dopts label input{margin-top:2px}
.dopts label input{accent-color:#4c8dff}
.dopts .lock{color:#6f7891}
.dbar{display:flex;align-items:center;gap:8px;padding:6px 12px;border-bottom:1px solid var(--line);background:#141821;flex-wrap:wrap}
.dbar #dstat{white-space:nowrap;flex:none}
.dbar #dmove,.dbar #drestore{white-space:nowrap}
.danger{background:#5a2230;border:1px solid #8d3546;color:#ffd6dc;padding:6px 12px;border-radius:6px;cursor:pointer}
.danger:disabled{opacity:.4;cursor:not-allowed}
</style></head><body>

<header>
  <h1>HiFi <span>播放列表工具</span> <span class="ver">v__VER__</span></h1>
  <span class="tag">卡根目录</span>
  <select id="drv" style="min-width:250px"></select>
  <button class="ghost" onclick="refreshDrives()">刷新盘符</button>
  <button class="ghost" onclick="pick('')">浏览…</button>
  <button class="pri" id="scanBtn" onclick="loadIndex()">扫描 / 载入</button>
  <button class="ghost" id="incBtn" onclick="incScan()">增量扫描…</button>
  <button class="ghost" id="fixBtn" onclick="repairTags()">补全标签</button>
  <button class="ghost" id="reBtn" onclick="startJob('')">重建全部</button>
  <button class="ghost" id="stopBtn" onclick="stopJob()" style="display:none;color:#ff9b9b">停止</button>
  <span id="stat" class="tag">未扫描</span>
</header>
<div class="prog" id="prog" style="display:none"><div class="progfill" id="progfill"></div><span id="progtxt"></span></div>

<div class="tabs">
  <div class="tab on" data-p="p1">① 生成播放列表</div>
  <div class="tab" data-p="p2">② 修复已有 m3u（改盘符）</div>
  <div class="tab" data-p="p3">③ 查重复</div>
</div>

<div class="wrap">
  <!-- ================= 页1 ================= -->
  <div class="page on" id="p1">
    <div class="split">
      <div class="col left">
        <div class="bar">
          <input id="q" type="text" placeholder="搜索：歌名 / 文件夹（空格分词）" style="flex:1" oninput="renderFiles()">
          <button onclick="checkAll(true)">全选结果</button>
          <button onclick="checkAll(false)">取消勾选</button>
          <label style="color:#8b93a7;font-size:11px;display:flex;align-items:center;gap:4px">
            <input type="checkbox" id="onlybad" style="accent-color:#ff6b6b" onchange="renderFiles()">只看损坏</label>
        </div>
        <div class="bar" style="border-top:1px solid var(--line)">
          <span id="fcnt" class="tag">0 个文件</span>
          <button class="ghost" onclick="sortFiles('name')">按文件名</button>
          <button class="ghost" onclick="sortFiles('dir')">按文件夹</button>
          <button class="ghost" onclick="sortFiles('size')">按大小</button>
          <span style="flex:1"></span>
          <button class="pri" onclick="addChecked()">加入列表 →</button>
        </div>
        <div class="list" id="files"><div class="empty">先选择卡根目录，点「扫描歌曲」<br>（插上卡后选对应的盘符即可，A 盘是播放器内部的叫法）</div></div>
      </div>
      <div class="col right">
        <div class="bar">
          <b>播放列表</b> <span id="pcnt" class="badge">0 首</span>
          <span style="flex:1"></span>
          <button class="ghost" onclick="moveSel(-1)">↑</button>
          <button class="ghost" onclick="moveSel(1)">↓</button>
          <button class="ghost" onclick="sortPl()">按名排序</button>
          <button class="ghost" onclick="clearPl()">清空</button>
        </div>
        <div class="list" id="pl"><div class="empty">左边勾歌 → 「加入列表」<br>列表内可拖动排序</div></div>
      </div>
    </div>

    <div class="cfg">
      <label>保存到</label>
      <select id="outmode" style="min-width:150px">
        <option value="Playlist">Playlist 文件夹（默认）</option>
        <option value="">卡根目录</option>
        <option value="__custom">自定义…</option>
      </select>
      <input id="outdir" type="text" style="width:168px;display:none" placeholder="相对卡根目录，如 Playlist">
      <button class="ghost" id="outpick" style="display:none" onclick="pick('outdir')">…</button>
      <label>文件名</label>
      <input id="fname" type="text" value="Playlist1" style="width:130px">
      <label>路径写法</label>
      <select id="mode">
        <option value="device">设备路径 A:\（推荐，和现在一样）</option>
        <option value="relative">相对路径（不含盘符）</option>
        <option value="local">本机绝对路径（当前盘符）</option>
      </select>
      <label>前缀</label>
      <input id="prefix" type="text" value="A:" style="width:52px">
      <label>分隔符</label>
      <select id="sep"><option value="\">\ 反斜杠</option><option value="/">/ 斜杠</option></select>
      <label>编码</label>
      <select id="enc">
        <option value="utf-8">UTF-8（与原文件一致）</option>
        <option value="utf-8-sig">UTF-8 带 BOM</option>
        <option value="gb18030">GB18030 / GBK</option>
      </select>
      <label>头部</label>
      <select id="header"><option value="none">无（裸路径）</option><option value="extm3u">#EXTM3U</option><option value="extinf">#EXTM3U + #EXTINF</option></select>
      <label>并发</label>
      <select id="workers"><option>4</option><option selected>8</option><option>12</option><option>16</option></select>
      <span style="flex:1"></span>
      <button onclick="preview()">预览</button>
      <button class="pri" onclick="save()">保存 m3u</button>
    </div>
    <pre id="pv">预览区：生成后的前若干行会显示在这里。</pre>
  </div>

  <!-- ================= 页2 ================= -->
  <div class="page" id="p2">
    <div class="bar">
      <span class="tag">卡根目录</span>
      <select id="drv2" style="min-width:230px"></select>
      <button class="ghost" onclick="syncDrv2()">同步上面的选择</button>
      <button class="pri" onclick="findM3U()">扫描卡上的 m3u</button>
      <span id="mstat" class="tag">未扫描</span>
      <span style="flex:1"></span>
      <button class="ghost" onclick="checkM(true)">全选</button>
      <button class="ghost" onclick="checkM(false)">取消</button>
    </div>
    <div class="list" id="mlist"><div class="empty">扫描后勾选要修的播放列表，多选可批量处理</div></div>
    <div class="cfg">
      <label>改成</label>
      <select id="rmode">
        <option value="device">设备路径（A:\ 开头）</option>
        <option value="local">当前盘符（在本机播放用）</option>
        <option value="relative">相对路径（不含盘符）</option>
      </select>
      <label>前缀</label>
      <input id="rprefix" type="text" value="A:" style="width:52px">
      <label>分隔符</label>
      <select id="rsep"><option value="\">\</option><option value="/">/</option></select>
      <label>编码</label>
      <select id="renc">
        <option value="utf-8">UTF-8</option>
        <option value="utf-8-sig">UTF-8 BOM</option>
        <option value="gb18030">GB18030</option>
      </select>
      <label><input type="checkbox" id="bak" checked style="accent-color:#4c8dff"> 备份为 .bak</label>
      <span style="flex:1"></span>
      <button onclick="rewrite(true)">预览改动</button>
      <button class="pri" onclick="rewrite(false)">执行</button>
    </div>
    <pre id="rpv">预览区：勾选文件后点「预览改动」，会显示改写前后的前几行。</pre>
  </div>

  <!-- ================= 页3 查重复 ================= -->
  <div class="page" id="p3">
    <div class="dopts" id="dopts">
      <label><input type="checkbox" data-opt="diff_artist"> 歌手不同也算疑似（同名同长）</label>
      <label><input type="checkbox" data-opt="same_artist_diff_dur" checked> 同歌手同名·时长不同 → 版本</label>
      <label><input type="checkbox" data-opt="remaster" checked> remaster / 重制 → 版本</label>
      <label><input type="checkbox" data-opt="offvocal" checked> Off Vocal / No Lead / アカペラ / 卡拉OK → 版本</label>
      <label><input type="checkbox" data-opt="instrumental" checked> Instrumental（单独一项）→ 版本</label>
      <label><input type="checkbox" data-opt="size" checked> TV / Anime / Game Size → 版本</label>
      <label><input type="checkbox" data-opt="chorus" checked> 合唱 / 独唱 / ソロ / デュエット → 版本</label>
      <label><input type="checkbox" data-opt="other" checked> 其它版本（ver./mix/live/acoustic…）→ 版本</label>
      <label><input type="checkbox" data-opt="merge_alias" checked> 括号里是译名 → 当作同一首</label>
      <label><input type="checkbox" data-opt="drop_source" checked> 括号里是来源说明 → 当噪音</label>
      <label><input type="checkbox" data-opt="merge_case" checked> 大小写/标点/全半角差异 → 视为同名</label>
      <label><input type="checkbox" data-opt="merge_artist" checked> 歌手多值/译名 → 视为同一歌手</label>
      <label class="lock"><input type="checkbox" checked disabled> 数字/罗马数字/调性/符号不同 → 永不合并</label>
    </div>
    <div class="dbar">
      <button class="pri" id="dgo" onclick="dupFind()">开始查找</button>
      <span id="dstat" class="tag">未查找</span>
      <span style="flex:1"></span>
      <select id="dtier" onchange="dupRender()">
        <option value="all">全部</option>
        <option value="confirm">只看确认重复</option>
        <option value="version">只看版本</option>
        <option value="suspect">只看疑似</option>
      </select>
      <button class="ghost" onclick="dupSelectAll(true)">全选待移</button>
      <button class="ghost" onclick="dupSelectAll(false)">全不选</button>
      <button class="ghost" id="drestore" onclick="dupRestore()" disabled>一键恢复（复核区为空）</button>
      <button class="danger" id="dmove" onclick="dupMove()" disabled title="移到卡上 _dupes_review，保留原目录结构，不删除">移动勾选的</button>
    </div>
    <div class="list" id="dlist"><div class="empty">点「开始查找」，按上面的开关决定哪些算重复、哪些算版本</div></div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const $ = s => document.querySelector(s);
let files = [], chosen = new Set(), pl = [], drives = [], m3us = [], mChosen = new Set();
let plCursor = -1;

function toast(msg, ms=3200){ const t=$('#toast'); t.textContent=msg; t.classList.add('on');
  clearTimeout(t._h); t._h=setTimeout(()=>t.classList.remove('on'), ms); }
const fmtSize = b => b >= 1073741824 ? (b/1073741824).toFixed(1)+'G' : (b>1048576 ? (b/1048576).toFixed(1)+'M' : (b>1024 ? Math.round(b/1024)+'K' : b+'B'));
window.onerror = (m,s,l,c,e) => toast('脚本错误：'+m+'（行 '+l+'）', 8000);
window.onunhandledrejection = e => toast('请求失败：'+(e.reason && e.reason.message || e.reason), 8000);

async function api(path, body){
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body||{})});
  return await r.json();
}

/* ---------- 盘符 ---------- */
const normRoot = p => String(p || '').replace(/[\\/]+$/, '').toLowerCase();
function driveOf(root){
  const r = normRoot(root);
  if (!r) return null;
  return drives.find(x => normRoot(x.root) === r
                      || r.startsWith(normRoot(x.root) + '\\')
                      || r.startsWith(normRoot(x.root) + '/')) || null;
}
function relOf(root, base){
  let r = String(root).replace(/\//g, '\\');
  const b = String(base).replace(/[\\/]+$/, '');
  if (!r.toLowerCase().startsWith(b.toLowerCase())) return '';
  return r.slice(b.length).replace(/^\\+/, '').replace(/\\/g, '/');
}
async function refreshDrives(){
  const j = await api('/api/drives');
  drives = j.drives || [];
  const opts = drives.map(d =>
    `<option value="${d.root}">${d.letter}  ${d.type}${d.label?' · '+d.label:''}${d.total_gb?'  ['+d.free_gb+'/'+d.total_gb+'G]':''}</option>`).join('');
  $('#drv').innerHTML = opts + `<option value="">— 手动输入 —</option>`;
  $('#drv2').innerHTML = opts;

  // 优先按「卷序列号」找回上次那张卡：盘符会变，序列号不会
  const s = loadState();
  let sel = '';
  if (s && s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d) sel = d.root + (s.rel || '').replace(/\//g, '\\');
  }
  if (!sel){
    const ved = drives.find(d => d.type.includes('可移动') && d.total_gb > 0)
              || drives.find(d => d.type.includes('可移动')) || drives[0];
    if (ved) sel = ved.root;
  }
  if (sel) setRoot(sel);
  if (s && s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d && normRoot(d.root) !== normRoot(s.root || ''))
      toast(`按卷序列号找回上次的卡：${(s.root || '').replace(/\\+$/, '')} → ${d.letter}`);
  }
  syncDrv2();
}
function syncDrv2(){
  const v = $('#drv').value;
  if (v && ![...$('#drv2').options].some(o => o.value === v))
    $('#drv2').innerHTML += `<option value="${v}">${v}</option>`;
  $('#drv2').value = v;
}
function setRoot(v){
  if (!v) return;
  v = String(v).replace(/\//g, '\\');
  const d = driveOf(v);
  if (d && normRoot(v) === normRoot(d.root)) v = d.root;   // 'G:' / 'g:/' 统一成 'G:\'
  if (![...$('#drv').options].some(o => o.value === v)){
    const label = d ? `${d.letter}  ${d.type}${d.label ? ' · ' + d.label : ''}` : v;
    $('#drv').innerHTML += `<option value="${v}">${label}</option>`;
  }
  $('#drv').value = v;
  localStorage.setItem('m3u_root', v);
  const vv = volRel();
  if (vv.vol) localStorage.setItem('m3u_vol', vv.vol + '|' + vv.rel);
  syncDrv2();
}
$('#drv').addEventListener('change', () => {
  const v = $('#drv').value;
  if (!v) { const t = prompt('输入卡根目录，例如 E:\\'); if (t) setRoot(t); return; }
  setRoot(v);
});

async function pick(target){
  const init = $('#drv').value || '';
  toast('正在打开「选择文件夹」窗口…', 8000);
  const j = await api('/api/pick_folder', {initial: init});
  if (j.path){
    if (target === 'outdir'){
      $('#outmode').value = '__custom'; $('#outdir').value = j.path;
      toggleOutdir(); saveState();
    }
    else setRoot(j.path);
  } else toast('没选到目录（可以直接在下拉框里选盘符）');
}

/* ---------- 页1 ---------- */
let curJob = null, badCache = 0, tagsLoaded = false, lastRefresh = 0;

const fmtT = s => s < 60 ? Math.round(s) + 's'
  : Math.floor(s/60) + '分' + String(Math.round(s%60)).padStart(2,'0') + '秒';
const countBad = () => files.filter(f => f.bad).length;

function setBusy(on){
  ['scanBtn','reBtn','incBtn','fixBtn'].forEach(id => { const el = $('#'+id); if (el) el.disabled = on; });
  $('#stopBtn').style.display = on ? '' : 'none';
  $('#prog').style.display = on ? '' : 'none';
}

function updateProg(j){
  let pct, txt;
  if (j.phase === 'enum'){
    pct = 8;
    txt = `枚举文件… 已发现 ${j.found} 个 · 已用 ${fmtT(j.elapsed)}`;
  } else {
    pct = j.total ? Math.round(j.done * 100 / j.total) : 0;
    const eta = j.done > 0 ? Math.max(0, (j.total - j.done) * j.elapsed / j.done) : 0;
    txt = `${j.kind === 'repair' ? '补读标签' : '读取标签'} ${j.done}/${j.total} · ${pct}% · 已用 ${fmtT(j.elapsed)}`
        + (j.total ? ` · 剩余约 ${fmtT(eta)}` : '')
        + (j.bad ? ` · 读不出 ${j.bad}` : '');
  }
  $('#progfill').style.width = Math.max(4, Math.min(100, pct)) + '%';
  $('#progtxt').textContent = txt + (j.current ? '   ' + j.current : '');
}

async function loadIndex(){
  const root = $('#drv').value;
  if (!root) return;
  const j = await api('/api/scan', {root});
  if (j.error) return toast(j.error);
  if (!j.cached || !j.count){ if (!curJob) startJob(''); return; }
  files = j.files;
  badCache = j.bad || countBad();
  const alive = new Set(files.map(f => f.rel));
  chosen = new Set([...chosen].filter(r => alive.has(r)));
  pl = pl.filter(r => alive.has(r));
  $('#stat').textContent = `${j.count} 首 · ${j.timed} 有时长 · ${j.tagged} 有曲名`
    + (badCache ? ` · ${badCache} 损坏` : '') + ` · 缓存 ${hm(j.ts)}`;
  renderFiles(); renderPl();
}

async function startJob(sub){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/scan_start', {root, sub: sub || '', workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = false; lastRefresh = 0; setBusy(true); pollJob();
}

async function pollJob(){
  if (!curJob) return;
  const j = await api('/api/scan_status', {id: curJob});
  if (j.error){ setBusy(false); curJob = null; return toast(j.error); }
  updateProg(j);
  // 枚举一完成就先出列表，标签边读边补
  if (j.phase === 'tags' && j.total > 0 && j.kind !== 'repair'){
    if (!tagsLoaded){ tagsLoaded = true; await loadIndex(); }
    else if (Date.now() - lastRefresh > 6000){ lastRefresh = Date.now(); await loadIndex(); }
  }
  if (j.phase === 'done' || j.phase === 'cancelled' || j.phase === 'error'){
    const id = curJob; curJob = null; setBusy(false);
    await loadIndex();
    if (j.phase === 'done'){
      tooltipDone(j);
    } else if (j.phase === 'cancelled'){
      toast('已停止（本次结果未写入索引）');
    } else toast('扫描出错：' + (j.error || '未知'));
    return;
  }
  setTimeout(pollJob, 450);
}

function tooltipDone(j){
  if (j.kind === 'repair')
    return toast(j.total ? `补全标签完成：补回 ${j.added} 首 · 用时 ${j.elapsed}s`
                         : '没有需要补全的标签（曲名/歌手/专辑都齐）', 6000);
  toast(`索引完成：${j.count} 首 · 用时 ${j.elapsed}s` + (j.bad ? ` · ${j.bad} 个文件读取失败` : ''), 6500);
}

async function repairTags(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/repair_tags', {root, workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = false; lastRefresh = 0; setBusy(true); pollJob();
}

async function stopJob(){
  if (!curJob) return;
  await api('/api/scan_cancel', {id: curJob});
  toast('正在停止…', 1500);
}

async function incScan(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/pick_folder', {initial: root});
  if (!j.path) return;
  const norm = p => p.replace(/\//g, '\\').replace(/\\+$/, '');
  const R = norm(root), P = norm(j.path);
  if (P.toLowerCase() !== R.toLowerCase() && !P.toLowerCase().startsWith(R.toLowerCase() + '\\'))
    return toast('选的文件夹不在当前卡根目录里');
  const rel = P.slice(R.length).replace(/^\\+/, '').replace(/\\/g, '/');
  if (!rel) return startJob('');
  toast('只扫描：' + rel, 4000);
  startJob(rel);
}

const hm = ts => { const d = new Date(ts*1000);
  return `${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`; };
const mmss = s => `${Math.floor(s/60)}:${String(Math.round(s%60)).padStart(2,'0')}`;

function filtered(){
  const qs = $('#q').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const onlyBad = $('#onlybad').checked;
  let base = onlyBad ? files.filter(f => f.bad) : files;
  if (!qs.length) return base;
  return base.filter(f => { const t = f.tag || {};
    const s = (f.name+' '+f.dir+' '+(t.title||'')+' '+(t.artist||'')+' '+(t.album||'')).toLowerCase();
    return qs.every(q => s.includes(q)); });
}

function renderFiles(){
  const arr = filtered(), box = $('#files');
  const noTag = files.filter(f => !f.tag).length;
  $('#fcnt').textContent = `${arr.length} 个文件` + (chosen.size?` · 已选 ${chosen.size}`:'')
    + (noTag ? ` · ${noTag} 首无标签` : '');
  if (!arr.length){ box.innerHTML = '<div class="empty">没有匹配的文件</div>'; return; }
  const cap = 700, show = arr.slice(0, cap);
  box.innerHTML = show.map(f => {
    const t = f.tag || {}, main = t.title || f.name;
    const sub = [t.artist, t.album].filter(Boolean).join(' · ') || (f.dir || '—');
    const right = f.empty ? '0 字节' : (f.bad ? '读不出' : (t.dur ? mmss(t.dur) : fmtSize(f.size)));
    return `
    <div class="row ${chosen.has(f.rel)?'sel':''}" data-rel="${esc(f.rel)}" title="${esc(f.rel)}" ondblclick="addOne(this.dataset.rel)">
      <input type="checkbox" ${chosen.has(f.rel)?'checked':''} onclick="event.stopPropagation();toggle(this.dataset.rel,this.checked)" data-rel="${esc(f.rel)}">
      <span class="nm">${esc(main)}${f.bad?`<span class="badmark">${f.empty?'空文件':'损坏'}</span>`:''}</span>
      <span class="sb">${esc(sub)}</span>
      <span class="sz" ${f.bad?'style="color:#ff6b6b"':''}>${right}</span>
    </div>`; }).join('')
    + (arr.length>cap ? `<div class="empty">仅显示前 ${cap} 条，输入关键字继续缩小范围</div>` : '');
}
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));

function toggle(rel, on){ on ? chosen.add(rel) : chosen.delete(rel); renderFiles(); saveState(); }
function checkAll(on){ filtered().forEach(f => on ? chosen.add(f.rel) : chosen.delete(f.rel)); renderFiles(); saveState(); }
function sortFiles(k){
  const cmp = k==='size' ? (a,b)=>b.size-a.size
    : k==='dir' ? (a,b)=> (a.dir+a.name).localeCompare(b.dir+b.name,'zh')
    : (a,b)=> a.name.localeCompare(b.name,'zh');
  files.sort(cmp); renderFiles();
}
function addOne(rel){
  if (pl.includes(rel)) return toast('已在列表里');
  pl.push(rel); renderPl();
}
function addChecked(){
  const arr = [...chosen];
  if (!arr.length) return toast('先勾选歌曲');
  let n = 0;
  arr.forEach(rel => { if (!pl.includes(rel)) { pl.push(rel); n++; } });
  renderPl(); toast(`加入 ${n} 首` + (n<arr.length?`（${arr.length-n} 首重复已跳过）`:''));
}
function renderPl(){
  $('#pcnt').textContent = `${pl.length} 首`;
  const box = $('#pl');
  if (!pl.length){ box.innerHTML = '<div class="empty">左边勾歌 → 「加入列表」<br>列表内可拖动排序</div>'; saveState(); return; }
  const byRel = {}; files.forEach(f => byRel[f.rel] = f);
  box.innerHTML = pl.map((rel,i) => {
    const f = byRel[rel], t = (f && f.tag) || {};
    const name = t.title || rel.split('/').pop();
    const sub = [t.artist].filter(Boolean).join('');
    return `<div class="plrow" draggable="true" data-i="${i}" title="${esc(rel)}">
      <span class="idx">${i+1}</span>
      <span class="nm">${esc(name)}${sub?` <span class="dim2">— ${esc(sub)}</span>`:''}</span>
      <button class="x" onclick="rmOne(${i})">×</button></div>`;
  }).join('');
  box.querySelectorAll('.plrow').forEach(el => {
    el.onclick = e => { if (e.target.tagName==='BUTTON') return;
      plCursor = +el.dataset.i;
      box.querySelectorAll('.plrow').forEach(x=>x.style.background='');
      el.style.background = '#233050'; };
    el.ondragstart = e => { e.dataTransfer.setData('text/plain', el.dataset.i); el.classList.add('drag'); };
    el.ondragend = () => el.classList.remove('drag');
    el.ondragover = e => { e.preventDefault(); el.classList.add('over'); };
    el.ondragleave = () => el.classList.remove('over');
    el.ondrop = e => { e.preventDefault(); el.classList.remove('over');
      const from = +e.dataTransfer.getData('text/plain'), to = +el.dataset.i;
      if (from===to) return;
      const [m] = pl.splice(from,1); pl.splice(to,0,m); renderPl(); };
  });
  saveState();
}
function rmOne(i){ pl.splice(i,1); renderPl(); }
function clearPl(){ if (pl.length && confirm('清空播放列表？')) { pl=[]; renderPl(); } }
function moveSel(d){
  if (plCursor<0 || plCursor>=pl.length) return toast('先点选一首');
  const to = plCursor + d;
  if (to<0 || to>=pl.length) return;
  const [m] = pl.splice(plCursor,1); pl.splice(to,0,m);
  plCursor = to; renderPl();
  const el = $('#pl').querySelector(`.plrow[data-i="${to}"]`); if (el) el.style.background='#233050';
}
function sortPl(){ pl.sort((a,b)=> a.split('/').pop().localeCompare(b.split('/').pop(),'zh')); renderPl(); }

function outDir(){
  const v = $('#outmode').value;
  return v === '__custom' ? $('#outdir').value.trim() : v;
}
function toggleOutdir(){
  const c = $('#outmode').value === '__custom';
  $('#outdir').style.display = c ? '' : 'none';
  $('#outpick').style.display = c ? '' : 'none';
}
$('#outmode').addEventListener('change', () => { toggleOutdir(); saveState(); });
function cfg(){
  return { root: $('#drv').value, rels: pl, out_dir: outDir(),
    name: $('#fname').value.trim() || 'Playlist1', mode: $('#mode').value,
    prefix: $('#prefix').value || 'A:', sep: $('#sep').value,
    encoding: $('#enc').value, header: $('#header').value,
    ext: $('#fname').value.toLowerCase().endsWith('m3u8') ? '' : '.m3u' };
}
async function preview(){
  if (!pl.length) return toast('列表是空的');
  const j = await api('/api/save', Object.assign(cfg(), {dry_run:true}));
  if (j.error) return toast(j.error);
  $('#pv').textContent = j.lines.join('\n') + (j.lines.length>=400?'\n…':'' );
  if (j.warns && j.warns.length) toast(j.warns[0], 6000);
}
async function save(){
  if (!pl.length) return toast('列表是空的');
  const j = await api('/api/save', cfg());
  if (j.error) return toast(j.error);
  $('#pv').textContent = j.preview.join('\n');
  toast(`已保存 ${j.count} 首 → ${j.path}（${j.bytes} 字节，${$('#enc').value}）　拔卡前记得先「安全弹出」`, 6500);
  if (j.warns && j.warns.length) toast(j.warns[0], 6000);
}

/* ---------- 页2 ---------- */
async function findM3U(){
  const root = $('#drv2').value || $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/find_m3u', {root});
  if (j.error) return toast(j.error);
  m3us = j.items; mChosen.clear();
  $('#mstat').textContent = `${j.count} 个 m3u`;
  const box = $('#mlist');
  box.innerHTML = m3us.length ? m3us.map(m => `
    <div class="row" data-p="${esc(m.path)}" onclick="this.querySelector('input').click()">
      <input type="checkbox" onclick="event.stopPropagation()" onchange="mToggle(this.dataset.p,this.checked)" data-p="${esc(m.path)}">
      <span class="nm">${esc(m.name)}</span>
      <span class="dr">${esc(m.rel)}</span>
      <span class="sz">${fmtSize(m.size)}</span>
    </div>`).join('') : '<div class="empty">这个目录下没有找到 .m3u / .m3u8</div>';
}
function mToggle(p,on){ on ? mChosen.add(p) : mChosen.delete(p); }
function checkM(on){ m3us.forEach(m => on ? mChosen.add(m.path) : mChosen.delete(m.path));
  $('#mlist').querySelectorAll('input[type=checkbox]').forEach(c => c.checked = on); }

function rcfg(){
  return { paths: [...mChosen], card_root: $('#drv2').value || $('#drv').value,
    mode: $('#rmode').value, prefix: $('#rprefix').value || 'A:',
    sep: $('#rsep').value, encoding: $('#renc').value, backup: $('#bak').checked };
}
async function rewrite(dry){
  if (!mChosen.size) return toast('先勾选要处理的 m3u');
  if (!dry && !confirm(`将改写 ${mChosen.size} 个文件${$('#bak').checked?'（保留 .bak 备份）':''}，继续？`)) return;
  const j = await api('/api/rewrite', Object.assign(rcfg(), {dry_run: dry}));
  if (j.error) return toast(j.error);
  const rs = j.results || [];
  const out = rs.map(r => r.error ? `✗ ${r.path}\n    ${r.error}`
    : `${dry?'【预览】':'【已写入】'} ${r.path}\n  改动 ${r.changed}/${r.total} 行\n  原: ${r.before[0]||''}\n  新: ${r.after[0]||''}`).join('\n\n');
  $('#rpv').textContent = out;
  toast(dry ? `预览完成：共 ${rs.length} 个文件` : `已处理 ${rs.filter(r=>r.written).length} 个文件`);
}

/* ---------- 初始化 ---------- */
document.querySelectorAll('.tab').forEach(t => t.onclick = () => {
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));
  document.querySelectorAll('.page').forEach(x=>x.classList.remove('on'));
  t.classList.add('on'); $('#'+t.dataset.p).classList.add('on');
});
/* ---------- 上次状态 ---------- */
const SKEY = 'm3u_state_v3';
let restoring = false;
function loadState(){
  try{ return JSON.parse(localStorage.getItem(SKEY) || 'null'); }catch(e){ return null; }
}
function volRel(){
  const root = $('#drv').value || '';
  const d = driveOf(root);
  if (!d) return { vol: '', rel: '', root };
  return { vol: d.serial || '', rel: relOf(root, d.root), root };
}
function saveState(){
  if (restoring) return;
  try{
    const v = volRel();
    localStorage.setItem(SKEY, JSON.stringify({
      root: $('#drv').value, vol: v.vol, rel: v.rel,
      pl, chosen: [...chosen], q: $('#q').value,
      outmode: $('#outmode').value, outdir: $('#outdir').value, fname: $('#fname').value,
      mode: $('#mode').value, prefix: $('#prefix').value, sep: $('#sep').value,
      enc: $('#enc').value, header: $('#header').value, workers: $('#workers').value }));
  }catch(e){}
}
function applyState(){
  const s = loadState();
  if (!s) return;
  restoring = true;
  ['outmode','outdir','fname','mode','prefix','sep','enc','header','q','workers'].forEach(k => {
    const el = $('#' + k);
    if (el && s[k] != null && s[k] !== '') el.value = s[k];
  });
  toggleOutdir();
  // 卷序列号优先：盘符换了也要把卡找回来
  if (s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d) setRoot(d.root + (s.rel || '').replace(/\//g, '\\'));
  } else if (s.root){
    const d = driveOf(s.root);
    if (!d || d.total_gb > 0) setRoot(s.root);   // 空读卡器槽位就不要沿用了
  }
  const cur = volRel();
  const same = s.vol ? (cur.vol === s.vol && (s.rel || '') === cur.rel) : (s.root === cur.root);
  if (same){
    pl = s.pl || []; chosen = new Set(s.chosen || []);
    if (pl.length) toast('已恢复上次的播放列表：' + pl.length + ' 首');
  }
  restoring = false;
}
document.addEventListener('change', saveState);
$('#q').addEventListener('input', saveState);
$('#q').addEventListener('keydown', e => { if (e.key==='Enter') addChecked(); });
(async () => {
  await refreshDrives();
  const q = new URLSearchParams(location.search).get('root');
  if (q) setRoot(q.replace(/\\+$/, ''));
  applyState();
  if ($('#drv').value) loadIndex();
})();

// ---------------- 页3：查重复 ----------------
let dupGroups = [], dupLimit = 60;

function dupOpts(){
  const o = {};
  document.querySelectorAll('#dopts input[data-opt]').forEach(el => { o[el.dataset.opt] = el.checked; });
  return o;
}
function tierName(t){ return t === 'confirm' ? '确认重复' : (t === 'version' ? '版本' : '疑似'); }


async function dupReviewStat(){
  const root = $('#drv').value;
  const b = $('#drestore');
  if (!root){ if (b){ b.disabled = true; b.textContent = '一键恢复（未选卡）'; } return {count: 0, size: 0}; }
  try{
    const j = await api('/api/dupes_review', {root});
    if (j.error) return {count: 0, size: 0};
    if (b){
      b.disabled = !j.count;
      b.textContent = j.count ? `一键恢复（${j.count} 首 / ${fmtSize(j.size)}）` : '一键恢复（复核区为空）';
      b.title = j.count ? '把 _dupes_review 里的文件按原路径搬回去' : '';
    }
    return j;
  }catch(e){ return {count: 0, size: 0}; }
}

async function dupRestore(){
  const st = await dupReviewStat();
  if (!st.count) return toast('复核区是空的');
  if (!confirm(`把 _dupes_review 里的 ${st.count} 个文件（${fmtSize(st.size)}）按原路径搬回去？\n\n原位置已经有文件的不覆盖，会留在复核区并提示。`)) return;
  $('#drestore').disabled = true;
  try{
    const j = await api('/api/dupes_restore', {root: $('#drv').value});
    if (j.error) return toast(j.error);
    toast(`已恢复 ${j.restored.length} 首` +
      (j.conflicts.length ? `，${j.conflicts.length} 个因原位置已有文件被跳过` : '') +
      (j.left ? `，复核区还剩 ${j.left} 首` : '，复核区已清空') +
      (j.stuck && j.stuck.length ? `（${j.stuck.length} 个空目录没删掉，不影响文件）` : ''), 6000);
    await loadIndex();
    await dupFind();
    await dupReviewStat();
  } finally { dupBar(); }
}

async function dupFind(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  $('#dgo').disabled = true; $('#dstat').textContent = '查找中…';
  try{
    const j = await api('/api/dupes', {root, opts: dupOpts()});
    if (j.error) return toast(j.error);
    dupGroups = j.groups || [];
    dupGroups.forEach(g => {
      g.sel = new Set(g.tier === 'confirm' ? g.items.filter(i => i.rel !== g.keep).map(i => i.rel) : []);
    });
    dupLimit = 60;
    const st = j.stat;
    $('#dstat').textContent = `${st.groups} 组 · 确认 ${st.confirm} · 版本 ${st.version}${st.suspect ? ' · 疑似 ' + st.suspect : ''} · 可省 ${fmtSize(st.saved)}`;
    dupRender();
    dupReviewStat();
  } finally { $('#dgo').disabled = false; }
}

function dupFiltered(){
  const t = $('#dtier').value;
  return t === 'all' ? dupGroups : dupGroups.filter(g => g.tier === t);
}

function dupRender(){
  const arr = dupFiltered(), box = $('#dlist');
  if (!arr.length){ box.innerHTML = '<div class="empty">没有符合条件的组</div>'; dupBar(); return; }
  const show = arr.slice(0, dupLimit);
  box.innerHTML = show.map((g, i) => {
    const gid = dupGroups.indexOf(g);
    return `<div class="dgroup ${i < 2 ? 'open' : ''}">
      <div class="dghead" onclick="this.parentNode.classList.toggle('open')">
        <span class="chip ${g.tier}">${tierName(g.tier)}</span>
        <span class="dgtitle">${esc(g.title || g.items[0].title)}</span>
        <span class="dgnote">${esc(g.reason)} · ${g.items.length} 份 · ${g.tier === 'confirm' ? '可省 ' + fmtSize(g.saved) : '合计 ' + fmtSize(g.items.reduce((a, b) => a + b.size, 0))}</span>
      </div>
      <div class="dbody">
        ${g.items.map(it => {
          const isKeep = it.rel === g.keep, on = g.sel.has(it.rel);
          return `<div class="ditem ${isKeep ? 'keep' : ''}">
            <input type="checkbox" ${on ? 'checked' : ''} onchange="dupCheck(this,${gid})" data-rel="${esc(it.rel)}">
            <span class="nm" title="${esc(it.rel)}">${esc(it.name)}</span>
            <span class="ar" title="${esc(it.artist)}">${esc(it.artist || '—')}</span>
            <span class="al" title="${esc(it.album)}">${esc(it.album || '—')}</span>
            <span class="me">${it.dur ? mmss(it.dur) : '未知'}</span>
            <span class="sz">${fmtSize(it.size)}</span>
            <span class="ex">${esc(it.ext)}</span>
            <span class="dr" title="${esc(it.dir)}">${esc(it.dir || '—')}</span>
            ${isKeep && g.tier !== 'suspect' ? '<span class="keepbadge">保留</span>' : ''}
          </div>`;
        }).join('')}
      </div>
    </div>`;
  }).join('') + (arr.length > dupLimit
    ? `<div class="empty"><button onclick="dupLimit+=80;dupRender()">显示更多（还有 ${arr.length - dupLimit} 组）</button></div>` : '');
  dupBar();
}

function dupCheck(el, gid){
  const g = dupGroups[gid];
  if (!g) return;
  el.checked ? g.sel.add(el.dataset.rel) : g.sel.delete(el.dataset.rel);
  dupBar();
}

function dupAll(rel){
  let n = 0, sz = 0;
  dupGroups.forEach(g => g.sel.forEach(r => {
    n++;
    const it = g.items.find(x => x.rel === r);
    if (it) sz += it.size;
  }));
  return {n, sz};
}

function dupBar(){
  const {n, sz} = dupAll();
  const b = $('#dmove');
  b.disabled = !n;
  b.textContent = n ? `移动 ${n} 首（${fmtSize(sz)}）` : '移动勾选的';
}

function dupSelectAll(on){
  dupGroups.forEach(g => {
    g.sel = new Set();
    if (on) g.items.forEach(i => { if (i.rel !== g.keep) g.sel.add(i.rel); });
  });
  dupRender();
}

async function dupMove(){
  const rels = [];
  dupGroups.forEach(g => g.sel.forEach(r => rels.push(r)));
  if (!rels.length) return toast('没有勾选要移动的文件');
  if (!confirm(`把 ${rels.length} 个文件移动到卡上 _dupes_review\\（保留原目录结构，不会删除）？\n\n移动后这些文件会从列表里消失，播放器也不会再看到它们。`)) return;
  $('#dmove').disabled = true;
  try{
    const j = await api('/api/dupes_move', {root: $('#drv').value, rels});
    if (j.error) return toast(j.error);
    toast(`已移动 ${j.moved.length} 首 → ${j.dest}\\` + (j.errors.length ? `，${j.errors.length} 个失败` : ''));
    await loadIndex();
    await dupFind();
    await dupReviewStat();
  } finally { dupBar(); }
}
</script></body></html>
"""


def _duptest():
    """重复判定的回归用例：改规则前先跑这个，防止把已知坑踩回去"""
    O = DUP_OPTS_DEFAULT
    ok = fail = 0

    def check(label, cond):
        nonlocal ok, fail
        if cond:
            ok += 1
            print('  [OK] %s' % label)
        else:
            fail += 1
            print('  [FAIL] %s' % label)

    P = lambda t: _dup_parts(t, O)
    # 版本标记只在括号 / 破折号里生效，正文不误伤
    check('-Instrumental- 被识别为版本', any(c == 'instrumental' for c, _ in P('アリシア -Instrumental-')['sig']))
    check('-Instrumental- 从主体剥离', P('アリシア -Instrumental-')['base'] == P('アリシア')['base'])
    check('正文 Live Beyond!! 不当版本', not P('Live Beyond!!')['sig'])
    check('正文 ALIVE 不当版本', not P('ALIVE')['sig'])
    check('正文 あいつら全員同窓会 不当版本', not P('あいつら全員同窓会')['sig'])
    check('括号 (Believe) 不命中 live', not P('曲名 (Believe)')['sig'])
    check('括号 (Forever) 不命中 ver', not P('曲名 (Forever)')['sig'])
    check('括号 (Solitude) 不命中 solo', not P('曲名 (Solitude)')['sig'])
    check('括号 (TV Size) 命中 size', any(c == 'size' for c, _ in P('曲名 (TV Size)')['sig']))
    check('括号 (全員) 命中 chorus', any(c == 'chorus' for c, _ in P('曲名 (全員)')['sig']))
    # 译名合并 / 标点归一
    check('千本桜(千本樱) 与 千本桜 同主体', P('千本桜 (千本樱)')['base'] == P('千本桜')['base'])
    check('「曲名。」与「曲名」同主体', P('曲名。')['base'] == P('曲名')['base'])
    check('全角/半角 ペン：力：刀 同主体', P('ペン:力:刀')['base'] == P('ペン：力：刀')['base'])
    # 区分符不同绝不合并
    check('Realm of Light/Darkness 区分符不同',
          P('Between Two Worlds (Realm of Light)')['disc'] != P('Between Two Worlds (Realm of Darkness)')['disc'])
    check('Symbol △/○ 区分符不同',
          P('Symbol I：△')['disc'] != P('Symbol I：○')['disc'])
    check('MOZART KV 216/218 区分符不同',
          P('MOZART Violin Concerto in A major KV 216')['disc'] != P('MOZART Violin Concerto in A major KV 218')['disc'])
    # 歌手归一
    check('带句号/不带句号 是同一歌手',
          bool(_art_tokens('ずっと真夜中でいいのに。') & _art_tokens('ずっと真夜中でいいのに')))
    check('Aimer(エメ) 与 Aimer 重叠', bool(_art_tokens('Aimer(エメ)') & _art_tokens('Aimer')))
    check('CV 括号内名字可匹配', bool(_art_tokens('山田結衣(CV:高橋未奈美)') & _art_tokens('山田結衣')))
    check('逗号/分号/斜杠/顿号/& 多值拆分',
          bool(_art_tokens('初音ミク, 鏡音リン') & _art_tokens('鏡音リン; 巡音ルカ')) and
          bool(_art_tokens('初音ミク/鏡音リン') & _art_tokens('鏡音リン、巡音ルカ')) and
          bool(_art_tokens('初音ミク & 鏡音リン') & _art_tokens('巡音ルカ, 鏡音リン')))
    check('日文中点不是分隔符', _art_tokens('アイナ・ジ・エンド') == frozenset({'アイナジエンド'}))
    print('\n通过 %d / 失败 %d' % (ok, fail))
    return 0 if not fail else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        return selftest()
    if len(sys.argv) > 1 and sys.argv[1] == '--duptest':
        return _duptest()
    url = 'http://127.0.0.1:%d/' % PORT
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as e:
        # 已经在跑了（重复双击）：直接把浏览器指过去，不要抛错误
        if getattr(e, 'errno', None) in (48, 98, 10048) or 'address' in str(e).lower() or '10048' in str(e):
            print('  已经在运行了，直接打开： %s' % url)
            webbrowser.open(url)
            time.sleep(2)
            return
        raise
    print('  HiFi 播放列表工具 v%s  ->  %s' % (APP_VERSION, url))
    print('  索引缓存目录： %s' % CACHE_DIR)
    print('  关闭这个窗口即停止。')
    if '--no-open' not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def selftest():
    """自检：扫描 / 生成 / 重写 三条链路"""
    import tempfile
    base = tempfile.mkdtemp(prefix='m3u_')
    card = os.path.join(base, 'card')
    deep = os.path.join(card, 'other', '[测试][Hi-Res]けいおん! はいれぞ', 'Hi-Res')
    os.makedirs(deep)
    for n in ['001-夜に駆ける.flac', 'Don\'t say lazy [5人Ver.].mp3', '02. 軌跡.flac']:
        open(os.path.join(deep, n), 'wb').write(b'x' * 1024)
    open(os.path.join(card, 'other', 'readme.txt'), 'w').write('no')
    files, tr = scan_audio(card)
    print('scan:', len(files), 'truncated=', tr)
    for f in files:
        print('   ', f['rel'])
    rels = [f['rel'] for f in files]
    lines, warns = build_lines(rels, card, card, 'device', 'A:', '\\', 'none')
    print('device mode ->'); [print('   ', l) for l in lines]
    t = os.path.join(card, 'P.m3u')
    n = write_text(t, lines, 'utf-8', True)
    print('written', n, 'bytes; head=', open(t, 'rb').read(20))
    # 重写：改成当前盘符，再改回 A:
    r1 = rewrite_one(t, card, 'local', 'A:', '\\', 'utf-8')
    print('rewrite->local changed', r1['changed'], r1['after'][:2])
    r2 = rewrite_one(t, card, 'device', 'A:', '\\', 'utf-8')
    print('rewrite->device changed', r2['changed'], r2['after'][:2])
    same = open(t, 'rb').read() == ('\r\n'.join(lines) + '\r\n').encode('utf-8')
    print('roundtrip identical:', same)
    # 相对路径
    lines2, w2 = build_lines(rels, card, card, 'relative', 'A:', '\\', 'none')
    print('relative ->', lines2[:2], 'warns', w2)
    import shutil
    shutil.rmtree(base, ignore_errors=True)


if __name__ == '__main__':
    main()
