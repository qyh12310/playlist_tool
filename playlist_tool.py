# -*- coding: utf-8 -*-
"""
HiFi 播放器播放列表工具  (纯 Python 标准库，无第三方依赖)

功能一：勾选卡里的歌曲 -> 生成 m3u（设备路径 A: / 相对路径 / 本机路径可选）
功能二：把已有 m3u 的盘符批量重写（A: <-> 本机盘符 <-> 相对路径），自动备份

启动：双击 启动.bat，浏览器会自动打开 http://127.0.0.1:8765

模块划分（由粗到细，一行一个职责）：
  config.py    常量与路径（端口、版本、缓存目录、扩展名）
  core.py      基础工具：自然排序、盘符与卷序列号、索引缓存、文本读写、选目录对话框
  tags.py      音频标签读取（flac/mp3/wav/m4a/dsf/dff/ape/ogg）
  indexer.py   扫描与索引：枚举、并发读标签、后台任务（全量 / 增量 / 补全标签）
  m3u.py       m3u 生成、编码换行、盘符批量重写
  dupes.py     重复曲目检测 + `_dupes_review` 复核区搬移/恢复
  webui.py     内嵌页面（HTML/CSS/JS 一整个字符串）
  server.py    HTTP 路由（/api/*）
  playlist_tool.py  入口：参数、启动服务、自检
"""
import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer

from config import APP_VERSION, CACHE_DIR, PORT
from dupes import DUP_OPTS_DEFAULT, _art_tokens, _dup_parts, _feat_key, _fmt_delta
from indexer import scan_audio
from m3u import build_lines, rewrite_one, write_text
from server import Handler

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
    # feat. 是合作演唱标记：与无 feat 的版本、与不同客座者的版本都算「版本」，不是重复
    check('A 与 A feat.B 判为不同（feat 已识别）', _feat_key('A feat. B') != _feat_key('A'))
    check('同一客座者视为同一版本', _feat_key('A feat. B') == _feat_key('A Ft. B'))
    check('客座者不同视为不同版本', _feat_key('A feat. B') != _feat_key('A feat. C'))
    check('无 feat 不产生标记', _feat_key('A') is None)
    check('Afeat.B 粘连不当 feat', _feat_key('Afeat.B') is None)
    check('ClariS feat. 与 Pastel*Palettes 分开',
          _feat_key('ClariS feat.丸山彩(CV.前島亜美) from Pastel*Palettes')
          not in (None, _feat_key('Pastel*Palettes')))
    # 时长差的显示
    check('时长差格式化', _fmt_delta(7) == '7s' and _fmt_delta(189) == '3:09' and _fmt_delta(60) == '1:00')
    print('\n通过 %d / 失败 %d' % (ok, fail))
    return 0 if not fail else 1


def _port_busy(port):
    """端口上有没有人在听。
    不能靠 bind 报错来判断：ThreadingHTTPServer 的 allow_reuse_address 是开的，
    Windows 下第二个进程照样能绑上同一个端口，于是会出现「两个实例各绑一遍、
    浏览器连到哪个全看运气」——表现出来就是「改了代码却没生效」。"""
    import socket
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.5):
            return True
    except OSError:
        return False


def _is_ours(url):
    """占用端口的是不是本工具：/api/drives 是本工具独有的接口"""
    try:
        import urllib.request
        with urllib.request.urlopen(url + 'api/drives', timeout=1.5) as r:
            return 'drives' in json.loads(r.read().decode('utf-8'))
    except Exception:
        return False


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        return selftest()
    if len(sys.argv) > 1 and sys.argv[1] == '--duptest':
        return _duptest()
    url = 'http://127.0.0.1:%d/' % PORT
    if _port_busy(PORT):
        if _is_ours(url):
            print('  已经在运行了，直接打开： %s' % url)
            if '--no-open' not in sys.argv:
                webbrowser.open(url)
            time.sleep(1)
            return
        print('  端口 %d 被别的程序占用了，关掉它再启动。' % PORT)
        return
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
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
