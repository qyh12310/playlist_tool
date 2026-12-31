# -*- coding: utf-8 -*-
"""队列小工具纯函数的回归：从 webui.HTML 里抽出 queue-pure-begin/end 标记之间的
函数，交给 node 跑断言（去重 / 洗牌 / 拆分 / 时长排序 / 容量统计）。
不启服务、不碰卡。需要 node（与 AGENTS 的 JS 语法检查同一依赖）。"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from webui import HTML  # noqa: E402

m = re.search(r'/\* queue-pure-begin \*/(.*?)/\* queue-pure-end \*/', HTML, re.S)
if not m:
    print('[FAIL] webui 里找不到 queue-pure 标记')
    sys.exit(1)
FUNCS = m.group(1)

TESTS = r"""
const tests = [];
const T = (label, cond) => tests.push([label, !!cond]);
const J = JSON.stringify;

// 去重：保留首次出现的位置
T('去重保留首次出现', J(plDedupArr(['a','b','a','c','b'])) === J(['a','b','c']));
T('去重不动无重复的数组', J(plDedupArr(['a','b'])) === J(['a','b']));
T('去重空数组', J(plDedupArr([])) === J([]));

// 洗牌：是原数组的一个排列、不改原数组、同种子可复现
let seed = 42;
const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const arr = Array.from({length: 50}, (_, i) => 's' + i);
const sh = shuffleArr(arr, rnd);
T('洗牌长度不变且无重复', sh.length === 50 && new Set(sh).size === 50);
T('洗牌确实打乱了', J(sh) !== J(arr));
T('洗牌不改原数组', arr[0] === 's0' && arr[49] === 's49');
seed = 42;
T('同种子洗牌可复现', J(shuffleArr(arr, rnd)) === J(sh));

// 拆分：整除 / 余数 / 边界
T('拆分 5 首每 2 首 → 3 份（末份 1 首）', J(splitArr([1,2,3,4,5], 2)) === J([[1,2],[3,4],[5]]));
T('拆分整除', J(splitArr([1,2,3,4], 2)) === J([[1,2],[3,4]]));
T('拆分空列表 → 0 份', J(splitArr([], 3)) === J([]));
T('每份 0 首钳到 1', J(splitArr([1,2], 0)) === J([[1],[2]]));
T('非法 N 钳到 1', J(splitArr([1,2], 'abc')) === J([[1],[2]]));
T('N 大于总数 → 1 份', J(splitArr([1,2], 9)) === J([[1,2]]));

// 时长排序：升/降序，没时长的永远最后
const byRel = {a:{tag:{dur:100}}, b:{tag:{dur:50}}, c:{}, d:{tag:{dur:200}}, e:{tag:{}}};
T('时长升序（未知最后）', J(durSortArr(['a','b','c','d','e'], byRel, false)) === J(['b','a','d','c','e']));
T('时长降序（未知仍最后）', J(durSortArr(['a','b','c','d','e'], byRel, true)) === J(['d','a','b','c','e']));
const srcArr = ['a','b','c','d','e'];
durSortArr(srcArr, byRel, false);
T('时长排序不改原数组', J(srcArr) === J(['a','b','c','d','e']));

// 容量统计：大小 / 时长 / 不在索引 / 超容量
const cap = plCapacity(['a','b','c','x'],
  {a:{size:100,tag:{dur:10}}, b:{size:200,tag:{dur:20}}, c:{size:0}}, 250);
T('容量：大小求和', cap.size === 300);
T('容量：时长求和', cap.dur === 30);
T('容量：不在索引计数', cap.unknown === 1);
T('容量：超过剩余标红', cap.over === true);
T('容量：剩余为 0 不判超', plCapacity(['a'], {a:{size:100}}, 0).over === false);
T('容量：空列表', plCapacity([], {}, 100).size === 0);

let ok = 0, fail = 0;
for (const [label, cond] of tests){
  if (cond){ ok++; console.log('  [OK] ' + label); }
  else { fail++; console.log('  [FAIL] ' + label); }
}
console.log('\n通过 ' + ok + ' / 失败 ' + fail);
process.exit(fail ? 1 : 0);
"""

node = shutil.which('node')
if not node:
    print('[FAIL] 找不到 node，无法跑队列纯函数测试')
    sys.exit(1)
tmp = tempfile.mkdtemp(prefix='plq_')
try:
    js = os.path.join(tmp, 'queue_test.js')
    with open(js, 'w', encoding='utf-8') as f:
        f.write(FUNCS + '\n' + TESTS)
    p = subprocess.run([node, js], capture_output=True, text=True, encoding='utf-8')
    print(p.stdout, end='')
    if p.stderr:
        print(p.stderr, end='')
    sys.exit(p.returncode)
finally:
    shutil.rmtree(tmp, ignore_errors=True)