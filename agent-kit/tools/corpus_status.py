#!/usr/bin/env python3
"""全库状态汇总：一次跑完 8 本静态层五项检查 + 站点级校验，生成受管 Markdown 表格。

只依赖 Python 3 标准库（可选 `--engines` 追加运行需 Node + Playwright 的版面重合度测量）。

受管区块约定（写在 `04-架构演进与工程决策录.md`）：
    <!-- BEGIN:corpus-status（本区块由 tools/corpus_status.py --write 生成，勿手改） -->
    ...
    <!-- END:corpus-status -->

用法：
    python3 agent-kit/tools/corpus_status.py                  # 只打印，不写盘（默认）
    python3 agent-kit/tools/corpus_status.py --write          # 更新受管文档中的状态表
    python3 agent-kit/tools/corpus_status.py --json out.json
    python3 agent-kit/tools/corpus_status.py --engines        # 另跑需浏览器的版面重合度
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # agent-kit/
SITE = ROOT.parent                                      # 站点仓库根
SCRIPTS = ROOT / "acgn-handbook-builder-skill" / "scripts"

STATIC = (
    ("结构", "check_structure.py"),
    ("链接", "check_links.py"),
    ("索引覆盖", "check_index_coverage.py"),
    ("保留区", "check_float_zone.py"),
    ("视觉来源", "check_identity_source.py"),
)

BLOCK = "corpus-status"
BLOCK_DOCS = ("04-架构演进与工程决策录.md",)


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def tail_stats(out: str) -> str:
    m = re.search(r"结果：FAIL (\d+) · WARN (\d+)", out)
    return f"{m.group(1)}/{m.group(2)}" if m else "?"


def books() -> list[Path]:
    doc = SITE / "doc"
    return sorted(p for p in doc.iterdir() if p.is_dir() and (p / "index.html").exists())


def collect(engines: bool) -> dict:
    result: dict = {"books": [], "site": {}, "engines": {}}
    rc, out = run([sys.executable, str(SITE / "scripts" / "project_tools.py"), "verify"])
    m = re.search(r"Broken links \((\d+)\)", out)
    result["site"] = {
        "rc": rc,
        "broken_links": int(m.group(1)) if m else 0,
        "summary": "通过" if rc == 0 else "失败",
    }

    for b in books():
        row = {"book": b.name, "pages": len(list(b.glob("*.html")))}
        fails = 0
        detail = []
        for label, script in STATIC:
            _, o = run([sys.executable, str(SCRIPTS / script), str(b)])
            st = tail_stats(o)
            f = int(st.split("/")[0]) if st != "?" and st.split("/")[0].isdigit() else None
            if f is None:
                detail.append(f"{label}=?")
            elif f:
                fails += f
                detail.append(f"{label}={f}")
        row["fail"] = fails
        row["detail"] = "·".join(detail) if detail else "—"
        result["books"].append(row)

    if engines:
        rc3, o3 = run(["node", str(SCRIPTS / "check_layout_overlap.mjs"), str(SITE / "doc")])
        m3 = re.search(r"最像的一对是 (.+?)（(\d+)%）", o3)
        result["engines"]["layout_overlap"] = {
            "rc": rc3,
            "closest": f"{m3.group(1)} {m3.group(2)}%" if m3 else "?",
        }
    return result


def render(res: dict) -> str:
    lines = [
        "| 手册 | 页面 | 静态五层 FAIL | 失败项 |",
        "|---|---:|---:|---|",
    ]
    for r in res["books"]:
        lines.append(f'| `{r["book"]}` | {r["pages"]} | {r["fail"]} | {r["detail"]} |')
    tot_pages = sum(r["pages"] for r in res["books"])
    tot_fails = sum(r["fail"] for r in res["books"])
    lines.append("")
    s = res["site"]
    lines.append(f'- 站点级统一校验（`project_tools.py verify`）：**{s["summary"]}**（断链 {s["broken_links"]}）')
    lines.append(f"- 8 本手册（共 {tot_pages} 页）静态五层合计：**FAIL {tot_fails}**")
    if res.get("engines"):
        e = res["engines"].get("layout_overlap", {})
        lines.append(f'- 版面整体重合度：退出码 {e.get("rc", "?")}，最接近一对 {e.get("closest", "未跑")}（阈值 75%）')
    return "\n".join(lines)


def patch_doc(path: Path, body: str) -> bool:
    text = path.read_text(encoding="utf-8")
    begin = f"<!-- BEGIN:{BLOCK}"
    end = f"<!-- END:{BLOCK} -->"
    if begin not in text or end not in text:
        return False
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    new = f"{begin}（本区块由 tools/corpus_status.py --write 生成，勿手改） -->\n{body}\n{end}{tail}"
    if head + new != text:
        path.write_text(head + new, encoding="utf-8")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="全库状态汇总")
    ap.add_argument("--write", action="store_true", help="更新文档中的受管区块")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--engines", action="store_true", help="另跑需浏览器的版面重合度")
    args = ap.parse_args()

    if not (SITE / "doc").is_dir():
        print(f"[错误] 在 {SITE} 找不到 doc/，不像是站点仓库根", file=sys.stderr)
        return 2

    res = collect(args.engines)
    body = render(res)
    print("=" * 74)
    print(f" 全库状态  {SITE}")
    print("=" * 74)
    print(body)

    if args.write:
        for name in BLOCK_DOCS:
            p = ROOT / name
            if p.exists() and patch_doc(p, body):
                print(f"  已更新 {p.relative_to(SITE)}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    return 1 if any(r["fail"] for r in res["books"]) or res["site"]["rc"] else 0


if __name__ == "__main__":
    sys.exit(main())
