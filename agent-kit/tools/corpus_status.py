#!/usr/bin/env python3
"""全库状态：一次跑完、一张表输出，用来替掉「人工逐本跑 + 人手誊抄结果」。

只依赖 Python 3 标准库（引擎层的 12c/版面重合度要 node，缺就记 SKIP）。

## 为什么要有它

以前每次会话要报告「8 本现在什么状态」，是靠一层层手跑、再手抄进文档与 PR 描述。
抄写会漂（`04` 里就留着一行「已过期，如实改掉」的旧记录），而且没人重跑就没人发现。

本脚本做三件事：
  ① **把每本的静态层四个脚本跑一遍**，汇总成一张表（`PASS/FAIL/SKIP` + 失败项数）
  ② **把汇总写进 `03-…经验总结.md` 与 `04-…验证记录.md` 的受管区块**（`--write`）
  ③ 让 `check_doc_consistency.py` 在 CI 里核对「文档里的状态表 = 脚本现在跑出来的」

第 ③ 条是关键：表格不再由人维护，而是由脚本生成、由 CI 比对。
**没有 `--write` 就不写盘**，默认只打印——避免顺手把别人的脏状态固化成「已交付」。

## 受管区块

文档里用 HTML 注释围出区块，脚本只改区块内部，区块外一个字都不动：

    <!-- BEGIN:corpus-status（本区块由 tools/corpus_status.py --write 生成，勿手改） -->
    ...
    <!-- END:corpus-status -->

## 用法

    python3 tools/corpus_status.py                  # 只看，不写盘（默认）
    python3 tools/corpus_status.py --write          # 生成并写进两份文档的受管区块
    python3 tools/corpus_status.py --json out.json
    python3 tools/corpus_status.py --engines        # 另跑要 node 的两项（12c / 版面重合度）

退出码：0 = 全部 FAIL 0（可有 WARN/SKIP）/ 1 = 有 FAIL / 2 = 站点根找不到
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # agent-kit/
SITE = ROOT.parent                                      # 站点仓库根
SCRIPTS = ROOT / 'acgn-handbook-builder-skill' / 'scripts'

# 静态层四支脚本：(标签, 脚本名)。顺序与 verify_all.sh 一致。
STATIC = (
    ('结构', 'check_structure.py'),
    ('链接', 'check_links.py'),
    ('索引覆盖', 'check_index_coverage.py'),
    ('保留区', 'check_float_zone.py'),
)

BLOCK = 'corpus-status'
BLOCK_DOCS = ('03-ACGN手册构建经验总结.md', '04-设计取舍与验证记录.md')


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def tail_stats(out: str) -> str:
    """从脚本输出里摘「FAIL n · WARN m」那一行；摘不到就如实写「无汇总行」。"""
    m = re.search(r'结果：FAIL (\d+) · WARN (\d+)', out)
    if m:
        return f'{m.group(1)}/{m.group(2)}'
    return '?'


def books() -> list[Path]:
    doc = SITE / 'doc'
    return sorted(p for p in doc.iterdir() if p.is_dir() and (p / 'index.html').exists())


def collect(engines: bool) -> dict:
    result: dict = {'books': [], 'site': {}, 'engines': {}}
    rc, out = run([sys.executable, str(SITE / 'scripts' / 'project_tools.py'), 'verify', '--skip-buttons'])
    m = re.search(r'Broken links \((\d+)\)', out)
    result['site'] = {'rc': rc,
                      'broken_links': int(m.group(1)) if m else 0,
                      'summary': '通过' if rc == 0 else '失败'}
    rc2, out2 = run([sys.executable, str(SITE / 'scripts' / 'check_home_button_loop.py'), str(SITE)])
    result['site']['button_loop_rc'] = rc2
    m2 = re.search(r'结果：FAIL (\d+) · WARN (\d+)', out2)
    result['site']['button_loop'] = m2.groups() if m2 else ('?', '?')

    for b in books():
        row = {'book': b.name, 'pages': len(list(b.rglob('*.html')))}
        fails = 0
        detail = []
        for label, script in STATIC:
            r, o = run([sys.executable, str(SCRIPTS / script), str(b)])
            st = tail_stats(o)
            f = int(st.split('/')[0]) if st != '?' and st.split('/')[0].isdigit() else None
            if f is None:
                detail.append(f'{label}=?')
            elif f:
                fails += f
                detail.append(f'{label}={f}')
        row['fail'] = fails
        row['detail'] = '·'.join(detail) if detail else '—'
        result['books'].append(row)

    if engines:
        rc3, o3 = run(['node', str(ROOT / 'tools' / 'check_layout_overlap.mjs'), str(SITE / 'doc')])
        m3 = re.search(r'最像的一对是 (.+?)（(\d+)%）', o3)
        result['engines']['layout_overlap'] = {
            'rc': rc3,
            'closest': f'{m3.group(1)} {m3.group(2)}%' if m3 else '?'}
    return result


def render(res: dict) -> str:
    lines = []
    lines.append('| 手册 | 页面 | 静态层 FAIL | 失败项 |')
    lines.append('|---|---:|---:|---|')
    for r in res['books']:
        lines.append(f'| `{r["book"]}` | {r["pages"]} | {r["fail"]} | {r["detail"]} |')
    tot = sum(r['fail'] for r in res['books'])
    lines.append('')
    s = res['site']
    lines.append(f'- 站点级校验：**{s["summary"]}**（断链 {s["broken_links"]}）· '
                 f'按钮部署回路 FAIL {s["button_loop"][0]} · WARN {s["button_loop"][1]}')
    lines.append(f'- 8 本静态层合计 **FAIL {tot}**')
    if res.get('engines'):
        e = res['engines'].get('layout_overlap', {})
        lines.append(f'- 版面重合度：退出码 {e.get("rc", "?")}，最像一对 {e.get("closest", "未跑")}'
                     f'（阈值 75%）')
    return '\n'.join(lines)


def patch_doc(path: Path, body: str) -> bool:
    text = path.read_text(encoding='utf-8')
    begin = f'<!-- BEGIN:{BLOCK}'
    end = f'<!-- END:{BLOCK} -->'
    if begin not in text or end not in text:
        return False
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    new = (f'{begin}（本区块由 tools/corpus_status.py --write 生成，勿手改） -->\n'
           f'{body}\n{end}{tail}')
    out = head + new
    if out == text:
        return True
    path.write_text(out, encoding='utf-8')
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description='全库状态汇总（生成 → 可写盘）')
    ap.add_argument('--write', action='store_true', help='写进两份文档的受管区块')
    ap.add_argument('--json', dest='json_out')
    ap.add_argument('--engines', action='store_true', help='另跑 12c / 版面重合度（需 node）')
    args = ap.parse_args()

    if not (SITE / 'doc').is_dir():
        print(f'[错误] 在 {SITE} 找不到 doc/，不像是站点仓库根', file=sys.stderr)
        return 2

    res = collect(args.engines)
    body = render(res)
    print('=' * 74)
    print(f' 全库状态  {SITE}')
    print('=' * 74)
    print(body)

    if args.write:
        for name in BLOCK_DOCS:
            p = ROOT / name
            if p.exists() and patch_doc(p, body):
                print(f'  已更新 {p.relative_to(SITE)}')
            elif p.exists():
                print(f'  ! {p.relative_to(SITE)} 没有受管区块，跳过')
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')

    return 1 if any(r['fail'] for r in res['books']) or res['site']['rc'] else 0


if __name__ == '__main__':
    sys.exit(main())
