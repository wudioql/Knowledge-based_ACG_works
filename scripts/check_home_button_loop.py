#!/usr/bin/env python3
"""返回主页按钮的部署回路检查 —— 一份规格散在三处时，改一处忘一处不会报错。

只依赖 Python 3 标准库。

## 为什么单独一支脚本

按钮的位置与尺寸被写了三遍：

  ① `_shared/home-button.css` 的 `:root` —— 真源（`--reserved-*`），`check_float_zone.py` 也读它
  ② `scripts/project_tools.py` —— 部署前注入按钮的那个脚本，写死标签与 id
  ③ 站点文档（`CONTRIBUTING.md` / `ARCHITECTURE.md` / CSS 自己的注释）—— 描述按钮位置的那句话

三处任何一处漏改都不会报错：按钮只是变丑、或压住别的东西。静态层其余检查全绿。
本脚本把它变成可判定的：从 ① 解析真值，再要求 ② ③ 里提到同一变量时的取值与之一致。

## 一条实测教训（本脚本的第一版）

第一版还判「多本手册的 `_shared/style.css` 是不是复制对、名字有没有漂移」。
实测 8 本互比行相似度最高 **10%**、均值 **4%**——它们不是拷贝，各本类名天然不同，
于是 `viz__static` 在 7 本里「缺失」这类结论有 1440 条，全是噪音。判据已删。
**结论：跨本名字重合不是漂移；要判的是「同一份规格被抄成两处」这种真重复。**

用法：
    python3 check_home_button_loop.py <site-root>
    python3 check_home_button_loop.py <site-root> --json out.json

退出码：0 无 FAIL / 1 有 FAIL / 2 参数或目录错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 从 CSS 的 :root 读，不在本脚本里另存常量表 —— 「只解析、不自带」是这套工具的既定做法
# （见 check_float_zone.py 顶部说明）。顺序有意义：长的写在前面，否则 `--reserved-size`
# 会先吃掉 `--reserved-size-mobile` 的前缀，导致把桌面值报成移动值（第一版就是这个 bug）。
CSS_VARS = (
    '--reserved-size-mobile', '--reserved-right-mobile', '--reserved-bottom-mobile',
    '--reserved-size', '--reserved-right', '--reserved-bottom',
    '--reserved-gap-above', '--reserved-gap-below',
)
VAR_RE = r'(' + '|'.join(map(re.escape, CSS_VARS)) + r')'
CSS_SELECTOR = '#home-button'
DOC_FILES = ('_shared/home-button.css', 'CONTRIBUTING.md', 'ARCHITECTURE.md')
# 派生区间被手抄进规则文件与 skill：`bottom 88–136px × right 24–72px`（窄屏 72–114 × 16–58）。
# 它由 `--reserved-bottom + --reserved-size` 算出，不是独立规格 —— 改了尺寸而不改这句话，
# 文档就在骗下一个维护者。这是本仓库「同一事实抄三处」最典型的一例，所以专门判。
# 路径相对站点根，改在 PARITY_DOC_ROOTS 里声明——独立安装 skill 时这两本不存在，跳过即可。
BAND_DOCS = (
    '02-ACGN手册构建规则文件.md',
    'acgn-handbook-builder-skill/SKILL.md',
    'acgn-handbook-builder-skill/references/failure-modes.md',
)
PARITY_DOC_ROOTS = ('agent-kit', '')  # 先试 agent-kit/，再试站点根（fork 出去时文档可能挪过）


def parse_css_vars(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2).strip()
            for m in re.finditer(r'(--reserved-[\w-]+)\s*:\s*([^;}]+)', text)}


def px(value: str) -> float | None:
    """把 CSS 长度折成 px（1rem = 16px，与 check_float_zone.py 同口径）。"""
    m = re.fullmatch(r'([0-9.]+)(px|rem|em)', value.strip())
    if not m:
        return None
    return float(m.group(1)) * (16.0 if m.group(2) in ('rem', 'em') else 1.0)


def expected_bands(vals: dict[str, str]) -> dict[str, tuple[int, int]]:
    """保留区四段区间，全部由变量算出：底部 [bottom, bottom+size]、右侧 [right, right+size]。"""
    out: dict[str, tuple[int, int]] = {}
    for band, sfx in (('desktop', ''), ('mobile', '-mobile')):
        b = px(vals.get('--reserved-bottom' + sfx, ''))
        r = px(vals.get('--reserved-right' + sfx, ''))
        z = px(vals.get('--reserved-size' + sfx, ''))
        if None in (b, r, z):
            continue
        out[band] = (round(b), round(b + z), round(r), round(r + z))
    return out


def check_bands(site: Path, vals: dict[str, str], findings: list[dict]) -> int:
    """文档里手抄的派生区间必须等于变量算出来的区间。返回检查过的区间个数。"""
    bands = expected_bands(vals)
    if not bands:
        return 0
    known = {bands[b] for b in bands}
    checked = 0
    for doc in BAND_DOCS:
        p = next((site / r / doc for r in PARITY_DOC_ROOTS if (site / r / doc).exists()), None)
        if p is None:
            continue
        lines = p.read_text(encoding='utf-8').splitlines()
        for i, ln in enumerate(lines, 1):
            # 只看本行会漏判：SKILL.md 与 02 都把区间断在第二行，上一行的「返回主页按钮」
            # 才是语境。实测「只把 24–72px 改成 24–70px」「88–136→88–134」两次都这么漏过。
            # 判据因此放宽到「本行或往上一行提到 --reserved-* 或那两处按钮」。
            ctx = '\n'.join(lines[max(0, i - 2):i + 1])
            if not re.search(r'--reserved|返回主页按钮|注入的?返回|右下角', ctx):
                continue
            for m in re.finditer(r'(\d+)\s*[–\-~至]\s*(\d+)\s*px', ln):
                lo, hi = int(m.group(1)), int(m.group(2))
                checked += 1
                if not any(lo == b[0] and hi == b[1] or lo == b[2] and hi == b[3]
                           for b in known):
                    ok = ' / '.join(f'bottom {b[0]}–{b[1]} · right {b[2]}–{b[3]}'
                                    for b in bands.values())
                    findings.append({'level': 'FAIL', 'check': 'loop-band-drift',
                                     'msg': f'{p.relative_to(site)}:{i} 写区间 {lo}–{hi}px，'
                                            f'按 --reserved-* 算出应为 {ok}'})
    return checked


def check_loop(site: Path, findings: list[dict]) -> dict:
    css_path = site / '_shared' / 'home-button.css'
    gen_path = site / 'scripts' / 'project_tools.py'
    info: dict = {'css': str(css_path.relative_to(site)), 'vars': {}, 'generator': None,
                  'doc_claims': 0}

    if not css_path.exists():
        findings.append({'level': 'FAIL', 'check': 'loop-css-missing',
                         'msg': f'找不到 {info["css"]}：按钮规格没有真源，回路无法判定'})
        return info
    css = css_path.read_text(encoding='utf-8')
    vals = parse_css_vars(css)
    info['vars'] = vals

    # ①a 真源自己得齐：缺一个变量，注入后的按钮就没有尺寸可依
    missing = [v for v in CSS_VARS if v not in vals]
    if missing:
        findings.append({'level': 'FAIL', 'check': 'loop-css-vars',
                         'msg': f'home-button.css 缺变量：{", ".join(missing)}'})
    if CSS_SELECTOR not in css:
        findings.append({'level': 'FAIL', 'check': 'loop-css-selector',
                         'msg': f'home-button.css 里找不到 {CSS_SELECTOR}：注入脚本写的就是这个 id'})
    # ①b 真源里**长度类**的值必须可解析：`--reserved-size: 48px` 写成 `auto` 时，
    # 下游 check_float_zone.py 会静默跳过它（返回 None），事故就藏在「跳过」里。
    # 无量纲的倍率（`--reserved-hover-scale: 1.1`）不在此列——它本来就不是长度。
    for k, v in sorted(vals.items()):
        if k.endswith('-scale'):
            if not re.fullmatch(r'[0-9.]+', v):
                findings.append({'level': 'FAIL', 'check': 'loop-css-value',
                                 'msg': f'{k} = 「{v}」不是纯数字倍数'})
            continue
        if not re.fullmatch(r'[0-9.]+(px|rem|em)', v):
            findings.append({'level': 'FAIL', 'check': 'loop-css-value',
                             'msg': f'{k} = 「{v}」不是可解析长度（px/rem/em）；'
                                     f'下游保留区检查会静默跳过它'})

    # ② 注入脚本：同一个 id，且不许自己再抄一份尺寸
    if not gen_path.exists():
        findings.append({'level': 'WARN', 'check': 'loop-gen-missing',
                         'msg': f'找不到 {gen_path.relative_to(site)}：回路只验了 CSS 一侧'})
    else:
        gen = gen_path.read_text(encoding='utf-8')
        info['generator'] = str(gen_path.relative_to(site))
        if 'home-button' not in gen:
            findings.append({'level': 'FAIL', 'check': 'loop-gen-id',
                             'msg': f'{gen_path.name} 里没有 home-button：注入与样式对不上'})
        hard = sorted(set(re.findall(r'["\'](\d{2,3}px)["\']', gen)))
        if hard:
            findings.append({'level': 'WARN', 'check': 'loop-gen-hardcoded-size',
                             'msg': f'{gen_path.name} 里硬编码了尺寸 {hard}：'
                                     f'真源是 home-button.css 的 --reserved-*，再抄一份就会漂'})

    # ③ 文档里提到这几个变量时，写的数必须等于真源
    for doc in DOC_FILES:
        p = site / doc
        if not p.exists():
            continue
        for i, ln in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            for m in re.finditer(VAR_RE + r'[^0-9\n]{0,12}(\d+(?:\.\d+)?)(px|rem|em)', ln):
                name, num, unit = m.group(1), m.group(2), m.group(3)
                want = vals.get(name, '')
                if not want:
                    continue
                info['doc_claims'] += 1
                if f'{num}{unit}' != want:
                    findings.append({'level': 'FAIL', 'check': 'loop-doc-drift',
                                     'msg': f'{doc}:{i} 写 {name} = {num}{unit}，真值是 {want}'})
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description='返回主页按钮的部署回路检查')
    ap.add_argument('site', help='站点仓库根目录（含 _shared/ 与 scripts/）')
    ap.add_argument('--json', dest='json_out', help='把结果写成 JSON')
    args = ap.parse_args()

    site = Path(args.site).resolve()
    if not (site / '_shared').is_dir():
        print(f'[错误] {site} 下没有 _shared/，不像是站点根目录', file=sys.stderr)
        return 2

    findings: list[dict] = []
    info = check_loop(site, findings)
    info['bands_checked'] = check_bands(site, info.get('vars', {}), findings)
    fails = [f for f in findings if f['level'] == 'FAIL']
    warns = [f for f in findings if f['level'] == 'WARN']

    print('=' * 68)
    print(f'按钮部署回路检查  {site}')
    print(f'  真源 {info["css"]}：{len(info["vars"])} 个变量 · '
          f'注入脚本 {info["generator"]} · 文档里 {info["doc_claims"]} 处尺寸引用 · '
          f'派生区间 {info.get("bands_checked", 0)} 处')
    print('=' * 68)
    for f in findings:
        print(f'  {"✗" if f["level"] == "FAIL" else "!"} [{f["check"]}] {f["msg"]}')
    if not findings:
        print('  ✓ 全部通过')
    print('-' * 68)
    print(f'结果：FAIL {len(fails)} · WARN {len(warns)}')

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {'site': str(site), 'loop': info, 'fail': len(fails), 'warn': len(warns),
             'findings': findings}, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'JSON 已写入 {args.json_out}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
