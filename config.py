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
APP_VERSION = '1.6.1'
TAG_WORKERS = int(os.environ.get('M3U_WORKERS') or 8)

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
