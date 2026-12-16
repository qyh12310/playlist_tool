# -*- coding: utf-8 -*-
"""全局常量与路径。改端口、版本号、缓存位置都只动这里。"""
import os
import re
import sys

PORT = 8765
# 打包成 exe 后用 exe 所在目录；源码运行时用本文件所在目录
HERE = (os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
        else os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(HERE, 'cache')
APP_VERSION = '1.7.0'
TAG_WORKERS = int(os.environ.get('M3U_WORKERS') or 8)
# 标签解析器的「输出语义」版本。只要改动会改变 read_tags 的返回值（新增字段、编码判断、
# 块链解析、补读策略……）就 +1。缓存里记着读到它时的版本，比当前低时界面会提示重读标签：
# 否则老缓存会一直留着旧解析结果，只能靠用户自己想起「要重建」。v1.6.2 修 WAV 编码那次
# 就是没这个机制，得在 README 里写一句「记得重建」。
# v2：新增 sr / bd / ch / codec（音质档位用；只标档位，不代表真假无损）
# v3：AIFF 改走自己的解析器（原来错走 MP3，读不到 sr/bd）、APE 补位深/声道
TAG_VER = 3

AUDIO_EXTS = {
    '.flac', '.mp3', '.wav', '.dsf', '.dff', '.ape', '.m4a', '.aac', '.ogg',
    '.opus', '.wma', '.aif', '.aiff', '.wv', '.tak', '.mka', '.mp4', '.m4b', '.alac',
}
# 歌词 / 播放列表文件：这种目录里没有音乐，但通常要留着（清空文件夹时可排除）
LYRIC_EXTS = {'.lrc', '.lrcx', '.qrc', '.krc', '.lr2', '.lys', '.smi'}
PLAYLIST_EXTS = {'.m3u', '.m3u8', '.pls', '.wpl', '.apl', '.asx', '.xspf'}
SKIP_DIRS = {
    'system volume information', '$recycle.bin', 'recycled', 'found.000',
    '.trash', '.trashes', '.spotlight-v100', '.fseventsd',
    '_dupes_review', '_empty_trash', '_m3utest', '_inctest',
}
DRIVE_RE = re.compile(r'^([A-Za-z]):[\\/]')
