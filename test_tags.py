# -*- coding: utf-8 -*-
"""标签解析回归：所有样本都是**手工构造的二进制**，不需要真音频，也不会碰你的卡。

覆盖的是历史上真出过问题、或结构上最容易错的地方：
  ① FLAC 的元数据块链跨出 16KB 缓冲区（大封面专辑必有，靠绝对偏移补读）；
  ② FLAC 前面贴了 ID3v2 的非规范文件；
  ③ WAV 的 id3 / LIST 块排在 data 之后（抓轨工具常见）；
  ④ RIFF INFO 没有编码声明：GB18030 的日文、两字节的「月」、EAC 写死的全问号；
  ⑤ MP3 ID3v1 尾部标签的 GBK；
  ⑥ M4A 标签被 1MB 封面顶到 512KB 之外，要靠补读尾部才找得到；
  ⑦ OGG / APE / DSF 的基本路径与空文件容错。

跑法：python test_tags.py
"""
import os
import shutil
import struct
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tags  # noqa: E402

BASE = os.path.abspath('_tagstest')
ok = fail = 0


def check(label, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  [OK] %s' % label)
    else:
        fail += 1
        print('  [FAIL] %s  %s' % (label, extra))


def write(name, data):
    p = os.path.join(BASE, name)
    with open(p, 'wb') as f:
        f.write(data)
    return p


# ---------------------------------------------------------------- 二进制构造器
def syncsafe(n):
    return bytes([(n >> 21) & 0x7f, (n >> 14) & 0x7f, (n >> 7) & 0x7f, n & 0x7f])


def flac_block(typ, body, last=False):
    return bytes([typ | (0x80 if last else 0)]) + len(body).to_bytes(3, 'big') + body


def streaminfo(sr=44100, samples=200 * 44100, bd=16, ch=2):
    """34 字节 STREAMINFO，字段位置与 tags._tags_flac 的读法一一对应：
    采样率 = b[10:13] 的高 20 位；b[12] 的低 4 位是「声道数-1」(bit3..1) 和「位深-1」的
    最高位(bit0)；b[13] 的高 4 位是位深低位、低 4 位是总样本数的高 4 位。"""
    b = bytearray(34)
    b[0:2] = (4096).to_bytes(2, 'big')
    b[2:4] = (4096).to_bytes(2, 'big')
    b[10:13] = (sr << 4).to_bytes(3, 'big')
    b[12] = (b[12] & 0xF0) | (((ch - 1) & 0x07) << 1) | (((bd - 1) >> 4) & 0x01)
    b[13] = (((bd - 1) & 0x0F) << 4) | ((samples >> 32) & 0x0F)
    b[14:18] = (samples & 0xFFFFFFFF).to_bytes(4, 'big')
    return bytes(b)


def vorbis_body(kv, vendor=b'regress'):
    out = bytearray()
    out += len(vendor).to_bytes(4, 'little') + vendor
    out += len(kv).to_bytes(4, 'little')
    for k, v in kv.items():
        item = ('%s=%s' % (k, v)).encode('utf-8')
        out += len(item).to_bytes(4, 'little') + item
    return bytes(out)


def flac_file(kv=None, padding=0, with_id3=False, sr=44100, samples=200 * 44100, bd=16, ch=2):
    blocks = [flac_block(0, streaminfo(sr, samples, bd, ch))]
    if padding:
        blocks.append(flac_block(1, b'\x00' * padding))
    blocks.append(flac_block(4, vorbis_body(kv or {}), last=True))
    out = b'fLaC' + b''.join(blocks)
    if with_id3:
        id3 = id3v23([(b'TIT2', b'\x03' + '前缀标题'.encode('utf-8')),
                      (b'TPE1', b'\x03' + '前缀歌手'.encode('utf-8'))])
        out = id3 + out
    return out


def riff_chunk(cid, body):
    out = cid + len(body).to_bytes(4, 'little') + body
    if len(body) & 1:
        out += b'\x00'
    return out


def list_info(pairs):
    body = b'INFO'
    for k, raw in pairs:
        body += k + (len(raw) + 1).to_bytes(4, 'little') + raw + b'\x00'
        if (len(raw) + 1) & 1:
            body += b'\x00'
    return riff_chunk(b'LIST', body)


def wav_file(chunks, ch=2, sr=44100, bits=16):
    """标准 16 字节 WAVEFORMAT：wFormatTag(2) nChannels(2) nSamplesPerSec(4)
    nAvgBytesPerSec(4) nBlockAlign(2) wBitsPerSample(2)——少写 formatTag 会让后面全体错位。"""
    ba = ch * (bits // 8)
    fmt = ((1).to_bytes(2, 'little') + ch.to_bytes(2, 'little') + sr.to_bytes(4, 'little')
           + (sr * ba).to_bytes(4, 'little') + ba.to_bytes(2, 'little')
           + bits.to_bytes(2, 'little'))
    body = riff_chunk(b'fmt ', fmt) + b''.join(chunks)
    return b'RIFF' + (len(body) + 4).to_bytes(4, 'little') + b'WAVE' + body


def aiff_chunk(cid, body):
    """AIFF 的块是「大端长度 + 奇数补一字节」，和 RIFF 的小端相反"""
    out = cid + len(body).to_bytes(4, 'big') + body
    if len(body) & 1:
        out += b'\x00'
    return out


def ext80(v):
    """把整数采样率写成 80 位扩展浮点（AIFF 的 COMM 用这个，不是整数）"""
    if not v:
        return b'\x00' * 10
    e = 0
    m = v
    while m < (1 << 63):
        m <<= 1
        e -= 1
    exp = 16383 + 63 + e
    return exp.to_bytes(2, 'big') + m.to_bytes(8, 'big')


def aiff_file(ch=2, sr=44100, bits=16, frames=200 * 44100, name=None):
    comm = (ch.to_bytes(2, 'big') + frames.to_bytes(4, 'big')
            + bits.to_bytes(2, 'big') + ext80(sr))
    body = aiff_chunk(b'COMM', comm)
    if name:
        body += aiff_chunk(b'NAME', name.encode('utf-8'))
    body += aiff_chunk(b'SSND', b'\x00' * 8 + b'\x00' * 64)
    return b'FORM' + (len(body) + 4).to_bytes(4, 'big') + b'AIFF' + body


def id3v23(frames):
    body = b''
    for fid, data in frames:
        body += fid + len(data).to_bytes(4, 'big') + b'\x00\x00' + data
    return b'ID3\x03\x00\x00' + syncsafe(len(body)) + body


def atom(typ, body):
    return (len(body) + 8).to_bytes(4, 'big') + typ + body


def data_atom(payload):
    return atom(b'data', b'\x00\x00\x00\x01' + b'\x00' * 4 + payload)


def mvhd(ts=44100, dur=200 * 44100):
    """duration 的单位是 timescale，不是毫秒 —— 传秒数×timescale 才对。"""
    body = b'\x00' * 4                                   # version + flags
    body += b'\x00' * 4 + b'\x00' * 4                    # creation / modification
    body += ts.to_bytes(4, 'big') + dur.to_bytes(4, 'big')
    body += b'\x00' * 76
    return atom(b'mvhd', body)


def stsd(codec='alac', sr=44100, bd=16):
    """AudioSampleEntry：type 之后 28 字节，最后 4 字节是 16.16 的采样率；
    ALAC 还要再挂一个 alac magic cookie（位深在 type+13、采样率在 type+34）。"""
    hdr = b'\x00' * 6 + (1).to_bytes(2, 'big')                       # reserved + dref idx
    hdr += b'\x00' * 8 + (2).to_bytes(2, 'big') + (16).to_bytes(2, 'big')
    hdr += b'\x00' * 2 + b'\x00' * 2 + (sr << 16).to_bytes(4, 'big')
    if codec != 'alac':
        body = atom(b'mp4a', hdr)
    else:
        ck = (0).to_bytes(4, 'big') + (4096).to_bytes(4, 'big')      # version/flags, frameLength
        ck += bytes([0, bd, 40, 10, 14, 2])                          # 兼容版本/位深/pb/mb/kb/声道
        ck += (255).to_bytes(2, 'big')                               # maxRun
        ck += (0).to_bytes(4, 'big') + (0).to_bytes(4, 'big')        # maxFrameBytes, avgBitRate
        ck += sr.to_bytes(4, 'big')
        body = atom(b'alac', hdr) + atom(b'alac', ck)
    return atom(b'stsd', (0).to_bytes(4, 'big') + (1).to_bytes(4, 'big') + body)


def m4a_file(kv, pad_before_tags=0, dur_sec=200, codec=None, sr=44100, bd=16):
    ilst = b''
    if pad_before_tags:
        # free atom 把后面的标签推到 512KB 之外，模拟「大封面挡住 ©ART」
        ilst += atom(b'free', b'\x00' * pad_before_tags)
    for tag, val in kv.items():
        ilst += atom(tag, data_atom(val.encode('utf-8')))
    meta = atom(b'meta', b'\x00' * 4 + atom(b'ilst', ilst))
    extra = stsd(codec, sr, bd) if codec else b''
    moov = atom(b'moov', mvhd(dur=dur_sec * 44100) + meta + extra)
    ftyp = atom(b'ftyp', b'M4A ' + (0).to_bytes(4, 'big') + b'M4A mp42isom')
    return ftyp + moov


def ogg_file(kv, sr=44100, ch=2):
    """第一个页装 vorbis 识别头（采样率在 '\x01vorbis' 之后 +12），
    第二个页装注释头——真文件就是这么分的。"""
    ident = b'\x01vorbis' + (0).to_bytes(4, 'little') + bytes([ch]) + sr.to_bytes(4, 'little')
    ident += b'\x00' * 12                      # 三个码率 + 块大小 + framing
    body = vorbis_body(kv)
    page = b'OggS' + b'\x00' * 22 + b'\x01' + b'\x00' * 8
    return page + ident + page + b'\x03vorbis' + body


def ape_file(kv, samples=200 * 44100, sr=44100, bits=16, ch=2):
    """APE 头 + 尾部 APETAGEX。头部按 v3.98+ 布局（帧参数在 [56:76]）。
    [60:64] 是「最后一帧的样本数」，[64:68] 是总帧数 —— 两者别写成同一个值。
    [68:70] 位深、[70:72] 声道数。"""
    head = bytearray(76)
    head[0:4] = b'MAC '
    head[4:6] = (3990).to_bytes(2, 'little')
    bpf = 73728 * 4
    tf = samples // bpf
    fin = samples % bpf
    if fin == 0:
        fin = bpf
    else:
        tf += 1
    head[56:60] = bpf.to_bytes(4, 'little')
    head[60:64] = fin.to_bytes(4, 'little')
    head[64:68] = tf.to_bytes(4, 'little')
    head[68:70] = bits.to_bytes(2, 'little')
    head[70:72] = ch.to_bytes(2, 'little')
    head[72:76] = sr.to_bytes(4, 'little')
    items = b''
    for k, v in kv.items():
        kb = k.encode('utf-8') + b'\x00'
        vb = v.encode('utf-8')
        items += len(vb).to_bytes(4, 'little') + b'\x00' * 4 + kb + vb
    tag = b'APETAGEX' + (2000).to_bytes(4, 'little')
    tag += (32 + len(items)).to_bytes(4, 'little') + len(kv).to_bytes(4, 'little')
    tag += (0).to_bytes(4, 'little') + b'\x00' * 8
    return bytes(head) + b'\x00' * 64 + tag + items


def dsf_file(title, samples=200 * 44100, sr=2822400):
    head = bytearray(92)
    head[0:4] = b'DSD '
    fmt = b'fmt ' + (52).to_bytes(8, 'little') + (1).to_bytes(4, 'little')
    fmt += (0).to_bytes(4, 'little') + (2).to_bytes(4, 'little')
    fmt += (2).to_bytes(4, 'little') + sr.to_bytes(4, 'little')
    fmt += (1).to_bytes(4, 'little') + samples.to_bytes(8, 'little')
    fmt += (4096).to_bytes(4, 'little') + b'\x00' * 4
    head[28:28 + len(fmt)] = fmt
    id3 = id3v23([(b'TIT2', b'\x03' + title.encode('utf-8'))])
    ptr = 92 + 64                                        # 数据块之后放 ID3
    head[20:28] = ptr.to_bytes(8, 'little')
    return bytes(head) + b'\x00' * 64 + id3


# ---------------------------------------------------------------- 开始
if os.path.isdir(BASE):
    shutil.rmtree(BASE)
os.makedirs(BASE)

print('FLAC')
p = write('basic.flac', flac_file({'TITLE': '夜に駆ける', 'ARTIST': 'YOASOBI', 'ALBUM': 'THE BOOK'},
                                  sr=44100, samples=200 * 44100))
t = tags.read_tags(p)
check('基本字段', t.get('title') == '夜に駆ける' and t.get('artist') == 'YOASOBI'
      and t.get('album') == 'THE BOOK', t)
check('时长由采样率与总样本数算出', t.get('dur') == 200, t.get('dur'))

p = write('pad.flac', flac_file({'TITLE': '跨缓冲区', 'ARTIST': 'PADDING'},
                                padding=20000))          # 单块 20KB > 16KB 缓冲
t = tags.read_tags(p)
check('元数据块 20KB 跨出 16KB 缓冲仍能读到', t.get('title') == '跨缓冲区', t)

p = write('id3pre.flac', flac_file({'ARTIST': '只有歌手'}, with_id3=True))
t = tags.read_tags(p)
check('FLAC 前面贴 ID3v2：Vorbis 缺的字段用 ID3 补', t.get('title') == '前缀标题'
      and t.get('artist') == '前缀歌手', t)

print('WAV')
# data 在前、LIST 在后：块链必须走完整条才会看到标签
p = write('info.wav', wav_file([
    riff_chunk(b'data', b'\x00' * 1000),
    list_info([(b'INAM', '夜顔の告白'.encode('gb18030')),
               (b'IART', 'ヰ世界情緒'.encode('gb18030')),
               (b'IPRD', b'candy live 2')]),
]))
t = tags.read_tags(p)
check('data 之后的 LIST/INFO 能被读到', t.get('title') == '夜顔の告白', t)
check('GB18030 的 IART 不变成问号', t.get('artist') == 'ヰ世界情緒', t.get('artist'))
check('LIST 之后的 IPRD', t.get('album') == 'candy live 2', t.get('album'))

p = write('two_byte.wav', wav_file([
    riff_chunk(b'data', b'\x00' * 100),
    list_info([(b'INAM', '月'.encode('gb18030')),      # d4 c2，只有两个高位字节
               (b'IART', 'x'.encode())]),
]))
t = tags.read_tags(p)
check('两字节中文「月」不被当成 latin-1 放过', t.get('title') == '月', repr(t.get('title')))
check('同文件里 ASCII 值不受影响', t.get('artist') == 'x', t.get('artist'))

p = write('allq.wav', wav_file([
    riff_chunk(b'data', b'\x00' * 100),
    list_info([(b'INAM', b'???'), (b'IART', b'?? ?')]),
]))
t = tags.read_tags(p)
check('整段都是问号的字段视为没写', not t.get('title') and not t.get('artist'), t)

p = write('id3after.wav', wav_file([
    riff_chunk(b'data', b'\x00' * 441000),        # 441000 B / 176400 Bps = 2.5 s
    riff_chunk(b'id3 ', id3v23([(b'TIT2', b'\x01' + '後ろのID3'.encode('utf-16'))])),
]))
t = tags.read_tags(p)
check('data 之后的 id3 块（UTF-16 编码）', t.get('title') == '後ろのID3', repr(t.get('title')))
check('WAV 时长按 data 大小与字节率算', t.get('dur') == 2, t.get('dur'))

print('MP3')
# 只有 ID3v1 尾部：标题用 GBK 写，验证 _dec_legacy 的兜底。ID3v1 固定 128 字节
# （3 头 + 30 标题 + 30 歌手 + 30 专辑 + 4 年份 + 30 注释 + 1 流派），少一截就取不到。
tail = (b'TAG' + '七里香'.encode('gbk').ljust(30, b'\x00')
        + '周杰伦'.encode('gbk').ljust(30, b'\x00')
        + '七里香'.encode('gbk').ljust(30, b'\x00')
        + b'2004' + b'\x00' * 30 + b'\x00')
check('ID3v1 尾部样本正好 128 字节', len(tail) == 128, len(tail))
p = write('v1.mp3', b'\xff\xfb\x90\x00' + b'\x00' * 400 + tail)
t = tags.read_tags(p)
check('ID3v1 的 GBK 标题', t.get('title') == '七里香', repr(t.get('title')))
check('ID3v1 的 GBK 歌手', t.get('artist') == '周杰伦', repr(t.get('artist')))

print('M4A')
p = write('basic.m4a', m4a_file({b'\xa9nam': '打上花火', b'\xa9ART': 'DAOKO',
                                 b'\xa9alb': '打上花火'}, dur_sec=289))
t = tags.read_tags(p)
check('基本字段', t.get('title') == '打上花火' and t.get('artist') == 'DAOKO', t)
check('mvhd 的时长', t.get('dur') == 289, t.get('dur'))

# 标签被 1MB 的 free atom 推到 512KB 之外，只能靠补读尾部/全读兜底
p = write('bigcover.m4a', m4a_file({b'\xa9nam': '封面之后', b'\xa9ART': '被挡住的人'},
                                   pad_before_tags=1024 * 1024))
t = tags.read_tags(p)
check('标签在 512KB 之后仍能找到', t.get('title') == '封面之后' and t.get('artist') == '被挡住的人', t)

print('OGG / APE / DSF')
p = write('x.ogg', ogg_file({'TITLE': 'オーガ', 'ARTIST': 'ogg歌手'}))
t = tags.read_tags(p)
check('Vorbis comment', t.get('title') == 'オーガ' and t.get('artist') == 'ogg歌手', t)

p = write('x.ape', ape_file({'Title': '猿', 'Artist': 'APE歌手'}))
t = tags.read_tags(p)
check('APE 尾部标签', t.get('title') == '猿' and t.get('artist') == 'APE歌手', t)
check('APE 时长', t.get('dur') == 200, t.get('dur'))

p = write('x.dsf', dsf_file('DSD曲', samples=200 * 2822400))
t = tags.read_tags(p)
check('DSF 的 ID3 与时长', t.get('title') == 'DSD曲' and t.get('dur') == 200, t)

print('音质档位（只标档位，不代表真假无损）')
p = write('q16.flac', flac_file({'TITLE': 'x'}, sr=44100, samples=200 * 44100))
t = tags.read_tags(p)
check('FLAC 16bit/44.1k 位深与采样率', t.get('sr') == 44100 and t.get('bd') == 16, t)
check('FLAC 声道数与容器类型', t.get('ch') == 2 and t.get('codec') == 'flac', t)
p = write('q24.flac', flac_file({'TITLE': 'y'}, sr=96000, samples=200 * 96000, bd=24))
t = tags.read_tags(p)
check('FLAC 24bit/96k（Hi-Res 档）', t.get('sr') == 96000 and t.get('bd') == 24, t)
p = write('q24.wav', wav_file([riff_chunk(b'data', b'\x00' * 4000)], sr=96000, bits=24))
t = tags.read_tags(p)
check('WAV 的采样率/位深取自 fmt 块', t.get('sr') == 96000 and t.get('bd') == 24, t)
p = write('cd.aiff', aiff_file(ch=2, sr=44100, bits=16, name='af'))
t = tags.read_tags(p)
check('AIFF 16bit/44.1k（80 位扩展浮点采样率）',
      t.get('sr') == 44100 and t.get('bd') == 16 and t.get('ch') == 2, t)
check('AIFF 的时长与容器类型', t.get('dur') == 200 and t.get('codec') == 'aiff', t)
check('AIFF 的 NAME 块当标题', t.get('title') == 'af', t.get('title'))
p = write('hi.aiff', aiff_file(ch=2, sr=96000, bits=24, frames=200 * 96000))
t = tags.read_tags(p)
check('AIFF 24bit/96k 判得出 Hi-Res 档（原来走 MP3 解析器一律读不到）',
      t.get('sr') == 96000 and t.get('bd') == 24, t)
t = tags.read_tags(os.path.join(BASE, 'x.dsf'))
check('DSF 记成 DSD 档', t.get('sr') == 2822400 and t.get('bd') == 1 and t.get('codec') == 'dsd', t)
t = tags.read_tags(os.path.join(BASE, 'x.ape'))
check('APE 采样率与容器类型', t.get('sr') == 44100 and t.get('codec') == 'ape', t)
check('APE 的位深/声道取自 3.98+ 头 [68:72]', t.get('bd') == 16 and t.get('ch') == 2, t)
p = write('hi.ape', ape_file({}, samples=200 * 96000, sr=96000, bits=24))
t = tags.read_tags(p)
check('APE 24bit/96k 判得出 Hi-Res 档', t.get('sr') == 96000 and t.get('bd') == 24, t)
p = write('q.ogg', ogg_file({'TITLE': 'o'}, sr=48000))
t = tags.read_tags(p)
check('OGG 识别头里的采样率', t.get('sr') == 48000 and t.get('codec') == 'vorbis', t)
p = write('alac.m4a', m4a_file({b'\xa9nam': 'a'}, codec='alac', sr=48000, bd=24))
t = tags.read_tags(p)
check('m4a 里的 ALAC 是无损档（24/48）',
      t.get('codec') == 'alac' and t.get('sr') == 48000 and t.get('bd') == 24, t)
p = write('aac.m4a', m4a_file({b'\xa9nam': 'b'}, codec='mp4a', sr=44100))
t = tags.read_tags(p)
check('m4a 里的 AAC 是有损档', t.get('codec') == 'aac' and t.get('sr') == 44100, t)
check('没有 stsd 的 m4a 不瞎猜容器', not tags.read_tags(
    write('nostsd.m4a', m4a_file({b'\xa9nam': 'c'}))).get('codec'))

print('容错')
check('不存在的文件返回 {}', tags.read_tags(os.path.join(BASE, 'nope.flac')) == {})
check('不认识的扩展名返回 {}', tags.read_tags(write('x.txt', b'hello')) == {})
check('截断的 FLAC 头不抛异常', tags.read_tags(write('bad.flac', b'fLaC\x00\x00')) == {})
check('空文件不抛异常', tags.read_tags(write('empty.mp3', b'')) == {})
check('_all_q 只认两个以上的纯问号', tags._all_q('???') and not tags._all_q('?')
      and not tags._all_q('?:a?'))

shutil.rmtree(BASE)
print('\n通过 %d / 失败 %d' % (ok, fail))
sys.exit(1 if fail else 0)
