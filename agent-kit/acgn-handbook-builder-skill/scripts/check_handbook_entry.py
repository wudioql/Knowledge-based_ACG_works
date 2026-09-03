#!/usr/bin/env python3
"""站点仓库 `_data/handbooks.json` 新增条目的写法检查（只读，不改仓库）。

为什么单独成一个入口、不进 `verify_all.sh` 的六步：六步判的是「一本手册目录的内部质量」，
这里判的是「注册表里那段面向首页卡片的文案」——输入不同（要 `_data/handbooks.json`），
独立安装 skill 时根本没有这个文件，硬塞进六步只会多一条 SKIP 噪音。

判据来自站点仓库既有条目的实测（写这份规则时语料是 7 条），六个描述字段
（`subtitle` / `tags` / `summary` / `scale` / `structure` / `startHere`）的区间就是下面的 `BANDS`。
目标是**新条目和既有条目看起来像同一人所为**，
不是判文案好坏。区间越界一律 WARN；只有结构性错误才 FAIL。

用法：
    python3 check_handbook_entry.py <handbook-dir> [--registry <_data/handbooks.json>] [--all] [--json out.json]

退出码：0 无 FAIL（可有 WARN / SKIP）/ 1 有 FAIL / 2 参数或文件错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 六个描述字段的口径（基准 = 站点仓库 doc/ 下 7 本手册的实际登记）
BANDS = {
    'subtitle':  {'min': 6,  'max': 13, 'period': False},
    'tags':      {'min': 4,  'max': 6,  'item_min': 2, 'item_max': 9,
                  'total_min': 12, 'total_max': 30},
    'summary':   {'min': 25, 'max': 34, 'period': True},
    'scale':     {'min': 7,  'max': 45, 'period': False, 'digit': True, 'join': ' + '},
    'structure': {'min': 27, 'max': 35, 'period': True, 'needs': '适合'},
    'startHere': {'min': 18, 'max': 32, 'period': True, 'needs': '先'},
}


# 「不是知识域」的词表：读法 / 笔记法 / 知识模型名。它们该出现在 structure 的后半句，不该当标签。
METHOD_TAG_RE = re.compile(r'(笔记法|笔记体|学习法|记忆法|读书法|阅读法|拆解法|输出法|对照法|卡片盒|主题阅读|三项对照|三栏对照|索引法|方法论)')


def find_registry(start: Path):
    """从手册目录向上找 `_data/handbooks.json`（最多 6 层）；找不到返回 None。"""
    d = start.resolve()
    for _ in range(7):
        cand = d / '_data' / 'handbooks.json'
        if cand.is_file():
            return cand
        if d.parent == d:
            break
        d = d.parent
    return None


def load_items(path: Path):
    data = json.loads(path.read_text(encoding='utf-8'))
    items = data if isinstance(data, list) else data.get('handbooks') or []
    return [it for it in items if isinstance(it, dict)]


def check_field(name: str, entry: dict, handbook_dir: Path | None) -> list[dict]:
    out: list[dict] = []
    band = BANDS[name]
    val = entry.get(name)

    if val in (None, '', []):
        out.append({'level': 'WARN', 'check': f'{name}-missing',
                    'msg': f'`{name}` 留空：站点会回落到自动推导的通用文案，与既有条目的手工写法会明显不齐'})
        return out

    if name == 'tags':
        if not isinstance(val, list):
            out.append({'level': 'FAIL', 'check': 'tags-type', 'msg': '`tags` 不是数组'})
            return out
        if not (band['min'] <= len(val) <= band['max']):
            out.append({'level': 'WARN', 'check': 'tags-count',
                        'msg': f'`tags` {len(val)} 个，既有条目是 {band["min"]}-{band["max"]} 个（多为 4-5）'})
        for t in val:
            if not isinstance(t, str):
                out.append({'level': 'FAIL', 'check': 'tags-item', 'msg': f'`tags` 里有非字符串项：{t!r}'})
                continue
            if len(t) < band['item_min'] or len(t) > band['item_max']:
                out.append({'level': 'WARN', 'check': 'tags-item-length',
                            'msg': f'标签「{t}」{len(t)} 字，既有条目每项 {band["item_min"]}-{band["item_max"]} 字'})
            if re.search(r'[，。、,;；/]', t):
                out.append({'level': 'WARN', 'check': 'tags-punct',
                            'msg': f'标签「{t}」含标点；既有条目的标签都是短名词，不带标点'})
            if re.search(METHOD_TAG_RE, t):
                out.append({'level': 'WARN', 'check': 'tags-method-name',
                            'msg': f'标签「{t}」是读法 / 知识模型名，不是知识域；首页把它当领域标签渲染，'
                                   '这类内容属于 `structure` 后半句（「适合…阅读」）'})
        total = sum(len(t) for t in val if isinstance(t, str))
        if not (band['total_min'] <= total <= band['total_max']):
            out.append({'level': 'WARN', 'check': 'tags-total',
                        'msg': f'`tags` 字数之和 {total}（{len(val)} 个），既有条目落在 '
                               f'{band["total_min"]}-{band["total_max"]} 字；每项 9 字是容错，'
                               '总字数才是首页那一行标签的实际宽度'})
        return out

    if not isinstance(val, str):
        out.append({'level': 'FAIL', 'check': f'{name}-type', 'msg': f'`{name}` 不是字符串'})
        return out

    n = len(val)
    if n < band['min'] or n > band['max']:
        out.append({'level': 'WARN', 'check': f'{name}-length',
                    'msg': f'`{name}` {n} 字，既有条目集中在 {band["min"]}-{band["max"]} 字'
                           f'（当前 {n} 字：{"偏短，卡片会显得空" if n < band["min"] else "偏长，会被首页卡片截断或与同排不齐"}）'})
    if band.get('period') and not val.endswith('。'):
        out.append({'level': 'WARN', 'check': f'{name}-period',
                    'msg': f'`{name}` 不以句号收尾；既有条目里这个字段都带「。」'})
    if band.get('period') is False and val.endswith('。'):
        out.append({'level': 'WARN', 'check': f'{name}-period',
                    'msg': f'`{name}` 带了句号；既有条目里这个字段都不加句号（它是短语，不是句子）'})
    if band.get('digit') and not re.search(r'\d', val):
        out.append({'level': 'WARN', 'check': f'{name}-digit',
                    'msg': f'`{name}` 没有数字；既有条目的写法是计数式的（卷数 / 篇数 / 页面组数）'})
    if band.get('join') and band['join'] not in val:
        out.append({'level': 'WARN', 'check': f'{name}-join',
                    'msg': f'`{name}` 没用「{band["join"]}」分段；既有条目一律写成「主体 + 附加 / 辅助页」的形状'})
    needs = band.get('needs')
    if needs and needs not in val:
        out.append({'level': 'WARN', 'check': f'{name}-pattern',
                    'msg': f'`{name}` 里找不到「{needs}」；既有条目的句式是'
                           + ('「A + B，适合…阅读/推进。」' if name == 'structure' else '「先…，再…（，最后…）。」')})
    if name in ('structure', 'startHere') and '，' not in val and band['min'] <= n <= band['max']:
        out.append({'level': 'WARN', 'check': f'{name}-comma',
                    'msg': f'`{name}` 是一口气的单句；既有条目用逗号分节（先/再、结构/适合）'})
    if name == 'startHere' and handbook_dir is not None:
        m = re.search(r'(?:https?://|www\.|\.html|href=|#\w)', val)
        if m:
            out.append({'level': 'WARN', 'check': 'starthere-is-link',
                        'msg': f'`startHere` 里出现了链接式写法（{m.group(0)}）；既有条目都是散文式阅读路径'
                               '（「先读总览，再按 4 个阶段推进。」），不写 href / URL'})
        for m in re.finditer(r'(?:index|characters|glossary|references|timeline)', val):
            if not (handbook_dir / f'{m.group(0)}.html').exists():
                out.append({'level': 'FAIL', 'check': 'starthere-page',
                            'msg': f'`startHere` 点到 {m.group(0)}，但手册目录里没有这个页面'})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='站点仓库 handbooks.json 新增条目写法检查')
    ap.add_argument('dir', help='手册目录（用于认 folder 与页面存在性）；--all 时可写仓库根')
    ap.add_argument('--registry', help='显式指定 _data/handbooks.json')
    ap.add_argument('--all', action='store_true', help='检查注册表里全部条目，而不是只看这一本')
    ap.add_argument('--json', help='把结果写成 JSON')
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f'[错误] 目录不存在：{root}', file=sys.stderr)
        return 2

    reg_path = Path(args.registry).resolve() if args.registry else find_registry(root)
    if reg_path is None or not reg_path.is_file():
        print('=' * 68)
        print(' 登记条目写法检查  SKIP')
        print('=' * 68)
        print('  ! 没找到 _data/handbooks.json（独立安装 skill、或手册不在站点仓库里时的正常结果）')
        print('  ! 这不是通过，也不是失败：交付说明的「已知限制」里按 SKIP 记')
        return 0
    try:
        items = load_items(reg_path)
    except Exception as exc:
        print(f'[错误] 解析 {reg_path} 失败：{exc}', file=sys.stderr)
        return 2

    folder = root.name
    if args.all:
        targets = items
    else:
        targets = [it for it in items if it.get('folder') == folder]
        if not targets:
            print('=' * 68)
            print(f' 登记条目写法检查  {reg_path.name}')
            print('=' * 68)
            print(f'  ✗ [entry-registered] 注册表里没有 folder="{folder}" 的条目（接入还没登记，或 folder 与目录名不一致）')
            print('-' * 68)
            print('结果：FAIL 1 · WARN 0')
            return 1

    all_findings: list[dict] = []
    for entry in targets:
        who = entry.get('folder', '?')
        if not entry.get('folder') or not entry.get('title'):
            all_findings.append({'level': 'FAIL', 'check': 'required-fields', 'folder': who,
                                 'msg': '`folder` 与 `title` 是必填'})
            continue
        if not args.all:
            hb = root
        else:
            cand = reg_path.parent.parent / 'doc' / who
            hb = cand if cand.is_dir() else None
        for name in BANDS:
            for f in check_field(name, entry, hb):
                f['folder'] = who
                all_findings.append(f)

    fails = [f for f in all_findings if f['level'] == 'FAIL']
    warns = [f for f in all_findings if f['level'] == 'WARN']
    print('=' * 68)
    print(f' 登记条目写法检查  {reg_path}')
    print(f'   条目 {len(targets)} · 判据 = 六个描述字段的既有写法（subtitle / tags / summary / scale / structure / startHere）')
    print('=' * 68)
    for f in all_findings:
        mark = '✗' if f['level'] == 'FAIL' else '!'
        print(f'  {mark} [{f["check"]}] {f["folder"]}: {f["msg"]}')
    if not all_findings:
        print('  ✓ 与既有条目的写法与字数对齐')
    print('-' * 68)
    print(f'结果：FAIL {len(fails)} · WARN {len(warns)}')
    if warns and not fails:
        print('（WARN 不阻断接入；越界处改不改由人判断——它只保证卡片观感整齐）')

    if args.json:
        Path(args.json).write_text(json.dumps({'registry': str(reg_path), 'checked': len(targets),
                                               'fail': len(fails), 'warn': len(warns),
                                               'findings': all_findings}, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'JSON 已写入 {args.json}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
