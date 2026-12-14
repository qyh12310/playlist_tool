# -*- coding: utf-8 -*-
"""音频标签读取。只读文件头 / 尾部若干 KB，不解析音频数据，失败一律返回 {}。"""
import os
import re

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


def _all_q(v):
    """整段都是问号：抓轨软件（EAC 之类）字符集设错时会把日文写成 '?'，这种值等于没写。

    例如「あなたに逢いたい」的 INAM 存成了 3f 3f 3f ... —— 源文件里的信息已经丢了，
    清空后界面会回退显示文件名，至少还能认出来。
    """
    s = (v or '').replace(' ', '') if isinstance(v, str) else ''
    return len(s) >= 2 and set(s) == {'?'}


def _norm(v, out=None):
    u = {str(k).upper(): (val or '') for k, val in (v or {}).items()}
    out = out or {}
    res = {
        'title': (u.get('TITLE') or out.get('title') or '').strip(),
        'artist': (u.get('ARTIST') or u.get('ALBUMARTIST') or out.get('artist') or '').strip(),
        'album': (u.get('ALBUM') or out.get('album') or '').strip(),
        'track': (u.get('TRACKNUMBER') or u.get('TRACK') or out.get('track') or '').strip(),
    }
    return {k: ('' if _all_q(x) else x) for k, x in res.items()}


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

        def attach(r):
            """STREAMINFO 里读到的时长/采样率/位深，别被 Vorbis 注释那一路丢掉。
            空结果保持空：截断/损坏的 FLAC 不该因为「知道自己是 flac」就变成有标签。"""
            for k in ('dur', 'sr', 'bd', 'ch'):
                if out.get(k) and not r.get(k):
                    r[k] = out[k]
            if r:
                r.setdefault('codec', 'flac')
            return r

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
                    # STREAMINFO 的位布局：b[10:13] 高 20 位是采样率，b[12] 的低 4 位是
                    # 「声道数-1」(bit3..1) 与「位深-1」的最高位(bit0)，b[13] 高 4 位是位深低位
                    ch = ((b[12] >> 1) & 0x07) + 1
                    bd = (((b[12] & 0x01) << 4) | (b[13] >> 4)) + 1
                    total = ((b[13] & 0x0f) << 32) | int.from_bytes(b[14:18], 'big')
                    if sr:
                        out['sr'] = sr          # STREAMINFO：采样率/位深是精确值
                    if bd:
                        out['bd'] = bd
                    if ch:
                        out['ch'] = ch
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
                return attach(r)
            off += 4 + ln
            if last:
                break
        if id3:
            return attach(_norm({k.upper(): v for k, v in id3.items() if v}, out))
        return attach(out)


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


def _dec_octet(raw):
    """没有编码声明的字节串（RIFF INFO 这类）：UTF-8 严格解优先，失败再按本地编码挑。

    比 _dec_legacy 宽松：此处 UTF-8 已被证实解不通，这本身就是强信号，不必再靠
    「连续高位字符 >= 3」判断乱码——否则「月」(d4 c2) 这种两字节中文会被直接放过。
    """
    try:
        return raw.decode('utf-8').strip()
    except UnicodeDecodeError:
        pass
    best = raw.decode('latin-1', 'replace').strip()
    score = _cjk(best)
    for enc in ('gb18030', 'shift_jis'):
        try:
            t = raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
        sc = _cjk(t)
        if sc > score:
            best, score = t, sc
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
            if sr:
                out['sr'] = sr              # MPEG 帧头：采样率可靠，位深无意义
            out['codec'] = 'mp3'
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
                    if sr:
                        out['sr'] = sr
                    if bits:
                        out['bd'] = bits
                    if ch:
                        out['ch'] = ch
                    out['codec'] = 'pcm'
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
                        raw = blob[q + 8:q + 8 + vl].split(b'\x00')[0]
                        # RIFF INFO 没有编码声明（不像 Vorbis/APE 规范就是 UTF-8），
                        # 抓轨工具写本地编码很常见：比如「ヰ世界情緒」→ a5 f0 ca c0 bd e7 c7 e9 be 77，
                        # 按 UTF-8 解就成了 8 个问号；「月」→ d4 c2 同样。
                        val = _dec_octet(raw)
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


def _ext80(b):
    """AIFF 的采样率是 80 位扩展浮点（IEEE 754 extended），不是整数"""
    if len(b) < 10:
        return 0
    e = int.from_bytes(b[0:2], 'big')
    m = int.from_bytes(b[2:10], 'big')
    if not e and not m:
        return 0
    if (e & 0x7FFF) == 0x7FFF:          # Inf / NaN
        return 0
    v = m * (2.0 ** ((e & 0x7FFF) - 16383 - 63))
    return int(round(v))


def _tags_aiff(path):
    """AIFF / AIFF-C：COMM 块给声道/位深/采样率，文字在 NAME/AUTH/ANNO 或 ID3 块里。

    之前这里错走 MP3 解析器（找帧头），AIFF 是未压缩 PCM、没有帧头，于是位深采样率
    全读不到，24bit 的 AIFF 会被当成「无损」而不是 Hi-Res。
    """
    out = {}
    with open(path, 'rb') as f:
        h = f.read(12)
        if len(h) < 12 or h[:4] != b'FORM' or h[8:12] not in (b'AIFF', b'AIFC'):
            return {}
        out['codec'] = 'aiff'
        pos, id3 = 12, b''
        for _ in range(64):
            f.seek(pos)
            ck = f.read(8)
            if len(ck) < 8:
                break
            cid, ln = ck[:4], int.from_bytes(ck[4:8], 'big')
            if cid == b'COMM' and ln >= 18:
                b = f.read(min(ln, 64))
                if len(b) >= 18:
                    ch = int.from_bytes(b[0:2], 'big')
                    bd = int.from_bytes(b[6:8], 'big')
                    sr = _ext80(b[8:18])
                    frames = int.from_bytes(b[2:6], 'big')
                    if ch:
                        out['ch'] = ch
                    if bd:
                        out['bd'] = bd
                    if 1000 <= sr <= 2000000:
                        out['sr'] = sr
                    if sr and frames:
                        out['dur'] = round(frames / sr)
            elif cid in (b'ID3 ', b'id3 '):
                id3 = f.read(min(ln, 1024 * 1024))
            elif cid == b'NAME' and not out.get('title'):
                out['title'] = _dec_octet(f.read(min(ln, 4096)).split(b'\x00')[0])
            elif cid == b'AUTH' and not out.get('artist'):
                out['artist'] = _dec_octet(f.read(min(ln, 4096)).split(b'\x00')[0])
            if ln <= 0:
                break
            pos += 8 + ln + (ln & 1)          # 块长是奇数时补一字节对齐

    t = _norm({k.upper(): v for k, v in _parse_id3(id3).items()} if id3 else {})
    for k, v in out.items():
        if v and not t.get(k):
            t[k] = v
    t.setdefault('codec', 'aiff')
    return t


def _tags_dsf(path):
    with open(path, 'rb') as f:
        h = f.read(92)
        if h[:4] != b'DSD ':
            return {}
        out = {}
        i = h.find(b'fmt ')
        if i >= 0 and len(h) >= i + 44:
            fs = int.from_bytes(h[i + 28:i + 32], 'little')
            bits = int.from_bytes(h[i + 32:i + 36], 'little')
            ch = int.from_bytes(h[i + 24:i + 28], 'little')
            ns = int.from_bytes(h[i + 36:i + 44], 'little')
            if fs:
                out['sr'] = fs
                out['codec'] = 'dsd'
            if bits:
                out['bd'] = bits
            if ch:
                out['ch'] = ch
            if fs and ns:
                out['dur'] = round(ns / fs)
        ptr = int.from_bytes(h[20:28], 'little')
        if not ptr:
            return out
        f.seek(ptr)
        t = _parse_id3(f.read(256 * 1024))
        for k in ('sr', 'bd', 'ch', 'codec', 'dur'):
            if out.get(k):
                t[k] = out[k]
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
            if fs:
                out['sr'] = fs              # DSD 的位深恒为 1bit，记着方便识别
                out['codec'] = 'dsd'
                out['bd'] = 1
            if ch:
                out['ch'] = ch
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
                for k in ('dur', 'sr', 'bd', 'ch', 'codec'):
                    if out.get(k):
                        t[k] = out[k]
                return t
        i = tail.rfind(b'ID3', 0, i)
    return out


def _tags_ogg(path):
    b = _readb(path, 192 * 1024)
    qual = {}
    # 真正的 Ogg 第一个包在 27 字节页头 + 段表之后，所以用 find 而不是从头比较
    i = b.find(b'\x01vorbis')
    if i >= 0 and len(b) >= i + 16:
        qual = {'sr': int.from_bytes(b[i + 12:i + 16], 'little'), 'codec': 'vorbis'}
    elif b.find(b'OpusHead') >= 0:
        qual = {'sr': 48000, 'codec': 'opus'}     # Opus 内部恒为 48k 输出
    i = b.find(b'\x03vorbis')
    if i < 0:
        return qual
    return dict(_norm(_vorbis(b[i + 7:i + 7 + 120000])), **qual)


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
            if ver >= 3980 and len(h) >= 76:
                bd = int.from_bytes(h[68:70], 'little')     # 位深 / 声道在 3.98+ 头里
                ch = int.from_bytes(h[70:72], 'little')
                if bd in (8, 16, 20, 24, 32):
                    out['bd'] = bd
                if 1 <= ch <= 8:
                    out['ch'] = ch
            if sr and tf > 0 and bpf > 0:
                out['dur'] = round(((tf - 1) * bpf + fin) / sr)
            if sr:
                out['sr'] = sr
                out['codec'] = 'ape'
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
    for k in ('dur', 'sr', 'bd', 'ch', 'codec'):
        if out.get(k):
            t[k] = out[k]
    return t


def _tags_mp4(path):
    out = {}

    def grab(moov):
        if not out.get('codec'):
            # stsd 里第一条 sample entry 决定这是 ALAC（无损）还是 AAC（有损）——
            # 光看 .m4a 扩展名分不出来，两种都用这个后缀
            i = moov.find(b'stsd')
            if i >= 0:
                win = moov[i:i + 8192]
                j = win.find(b'alac')
                k = win.find(b'mp4a')
                if j >= 0 and (k < 0 or j < k):
                    out['codec'] = 'alac'
                    if len(win) >= j + 32:            # AudioSampleEntry：+28 是 16.16 采样率
                        sr = int.from_bytes(win[j + 28:j + 32], 'big') >> 16
                        if 8000 <= sr <= 768000:
                            out['sr'] = sr
                    j2 = win.find(b'alac', j + 4)      # 真正的 alac cookie 在 entry 之后
                    # cookie 里 pb/mb/kb/声道数 各占 1 字节（不是 3/3/2），所以采样率在
                    # type+28、位深在 type+13。entry 头里那个 16.16 采样率不可靠：
                    # 实测 [ALAC 96kHz] 的曲子 entry 写 48000、cookie 才是 96000。
                    if j2 > 0 and len(win) >= j2 + 32:
                        bd = win[j2 + 13]
                        sr = int.from_bytes(win[j2 + 28:j2 + 32], 'big')
                        if bd in (8, 16, 20, 24, 32):
                            out['bd'] = bd
                        if 8000 <= sr <= 768000:
                            out['sr'] = sr
                        ch = win[j2 + 17]
                        if ch:
                            out['ch'] = ch
                elif k >= 0:
                    out['codec'] = 'aac'
                    if len(win) >= k + 32:
                        sr = int.from_bytes(win[k + 28:k + 32], 'big') >> 16
                        if 8000 <= sr <= 768000:
                            out['sr'] = sr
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
    res = _norm({k.upper(): v for k, v in out.items()})
    for k in ('dur', 'sr', 'bd', 'ch', 'codec'):
        if out.get(k):
            res[k] = out[k]
    return res


def read_tags(path, strict=False):
    """strict=True 时把 OSError（文件损坏/读不到）抛出去，便于统计坏文件"""
    ext = os.path.splitext(path)[1].lower()

    def _pick():
        if ext == '.flac':
            return _tags_flac(path)
        if ext in ('.mp3',):
            return _tags_mp3(path)
        if ext in ('.wav',):
            return _tags_wav(path)
        if ext in ('.aif', '.aiff'):
            return _tags_aiff(path)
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
        return {}

    try:
        t = _pick()
    except OSError:
        if strict:
            raise
        t = {}
    except Exception:
        t = {}
    # 统一出口：全是问号的字段视为没写（_tags_wav 这类不走 _norm 的也要覆盖到）
    return {k: ('' if _all_q(v) else v) for k, v in t.items()}
