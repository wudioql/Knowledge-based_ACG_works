#!/usr/bin/env python3
"""ACGN 手册索引覆盖率与「承诺-兑现」检查。

只依赖 Python 3 标准库。

检查：
  1. 索引覆盖率：每个知识单元编号是否至少被目录 / 索引 / 正文引用过一次
     （内容存在但从任何索引都发现不了，等于不存在）
     汇总行同时给出「编号可见覆盖率」——引用文案里带得上编号的比例，
     编号只住在 id 属性里时读者按编号找内容仍会扑空（详见 check_structure.py 的同名检查）
  2. 承诺兑现：「详见 / 参见 / 另见 / 下文 / 将在」等预告性措辞附近是否有真实链接
  3. 术语回链：术语表条目在其他页面首次出现处是否链接回术语页
  4. 引用性措辞是否配了可点击链接

用法：
    python3 check_index_coverage.py <handbook-dir> [--json out.json] [--min-coverage 0.95]

退出码：0 全通过 / 1 有 FAIL / 2 参数或目录错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

UNIT_ID = re.compile(r"^[a-z]{1,2}-\d{3}$")

PROMISE_WORDS = ["详见", "参见", "另见", "见下文", "下文展开", "将在", "见后文", "详细展开", "具体见"]

# 预告性措辞后多少字符内应出现链接
PROMISE_WINDOW = 120


class Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.hrefs: list[str] = []
        self.text_parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs_list):
        attrs = dict(attrs_list)
        if tag in ("script", "style"):
            self._skip_depth += 1
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a" and attrs.get("href"):
            self.hrefs.append(attrs["href"])

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            self.text_parts.append(data)

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", "".join(self.text_parts))


def main() -> int:
    ap = argparse.ArgumentParser(description="索引覆盖率与承诺兑现检查")
    ap.add_argument("dir")
    ap.add_argument("--json")
    ap.add_argument("--min-coverage", type=float, default=0.95, help="索引覆盖率下限，默认 0.95")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2
    pages = sorted(root.glob("*.html"))
    if not pages:
        print(f"[错误] {root} 下没有 .html 页面", file=sys.stderr)
        return 2

    raws: dict[str, str] = {}
    cols: dict[str, Collector] = {}
    for p in pages:
        raw = p.read_text(encoding="utf-8", errors="replace")
        raws[p.name] = raw
        c = Collector()
        c.feed(raw)
        c.close()
        cols[p.name] = c

    # ---- 1. 索引覆盖率 ----
    units: dict[str, str] = {}  # unit id -> 定义所在页
    for name, c in cols.items():
        for i in c.ids:
            if UNIT_ID.match(i):
                units[i] = name

    referenced: dict[str, list[str]] = {u: [] for u in units}
    for name, c in cols.items():
        for href in c.hrefs:
            if "#" not in href:
                continue
            frag = href.split("#", 1)[1]
            if frag in referenced:
                # 定义页自引用（如条目自身的固定链接）不计入「被索引」
                target_page = href.split("#", 1)[0] or name
                if not (target_page == name and units[frag] == name and href.startswith("#")):
                    referenced[frag].append(name)
                elif name != units[frag]:
                    referenced[frag].append(name)

    findings: list[dict] = []
    orphans = [u for u, refs in referenced.items() if not refs]
    coverage = 1.0 if not units else (len(units) - len(orphans)) / len(units)

    if units and coverage < args.min_coverage:
        findings.append(
            {
                "level": "FAIL",
                "page": "-",
                "check": "index-coverage",
                "msg": f"索引覆盖率 {coverage:.1%} 低于下限 {args.min_coverage:.0%}；"
                f"{len(orphans)} 个单元从未被任何目录/索引/正文链接引用："
                + ", ".join(sorted(orphans)[:12])
                + ("…" if len(orphans) > 12 else ""),
            }
        )
    elif orphans:
        findings.append(
            {
                "level": "WARN",
                "page": "-",
                "check": "index-coverage",
                "msg": f"{len(orphans)} 个单元未被引用（覆盖率 {coverage:.1%}，仍达标）："
                + ", ".join(sorted(orphans)[:12]),
            }
        )

    # ---- 2. 承诺兑现 ----
    for name, raw in raws.items():
        text = cols[name].text
        for word in PROMISE_WORDS:
            for m in re.finditer(re.escape(word), text):
                seg_start = m.start()
                seg = text[seg_start : seg_start + PROMISE_WINDOW]
                # 在原始 HTML 里找这段文字附近是否有 <a href>
                # 取该措辞前后各 400 字符的 HTML 窗口做判断
                idx = raw.find(word)
                found_link = False
                while idx != -1:
                    window = raw[max(0, idx - 200) : idx + 600]
                    if re.search(r"<a\s[^>]*href=", window, re.I):
                        found_link = True
                        break
                    idx = raw.find(word, idx + 1)
                if not found_link:
                    findings.append(
                        {
                            "level": "FAIL",
                            "page": name,
                            "check": "promise",
                            "msg": f"「{word}」附近没有任何链接：…{seg[:50]}…",
                        }
                    )
                break  # 每页每个措辞只报一次，避免刷屏

    # ---- 3. 术语回链 ----
    glossary_pages = [n for n in cols if "glossar" in n or "term" in n or "术语" in n]
    if glossary_pages:
        gp = glossary_pages[0]
        term_ids = {i for i in cols[gp].ids if i.startswith(("tm-", "term-"))}
        if term_ids:
            linked_terms = set()
            for name, c in cols.items():
                if name == gp:
                    continue
                for href in c.hrefs:
                    if "#" in href and gp in href:
                        linked_terms.add(href.split("#", 1)[1])
            never = term_ids - linked_terms
            if never:
                ratio = len(never) / len(term_ids)
                lvl = "FAIL" if ratio > 0.5 else "WARN"
                findings.append(
                    {
                        "level": lvl,
                        "page": gp,
                        "check": "term-backlink",
                        "msg": f"{len(never)}/{len(term_ids)} 个术语从未被正文回链，"
                        f"读者只能主动跑到术语页才能发现它们",
                    }
                )

    fails = [f for f in findings if f["level"] == "FAIL"]
    warns = [f for f in findings if f["level"] == "WARN"]

    # 编号可见覆盖率：引用文案里是否带上 M-014 这类可见编号
    pages_with_other_ref = {u: 0 for u in units}
    for u, refs in referenced.items():
        pages_with_other_ref[u] = len(set(refs))
    readable: dict[str, str] = {}
    for name, c in cols.items():
        readable[name] = c.text
    numbers_visible = sum(
        1
        for u, owner in units.items()
        if any(u.upper() in readable.get(pg, "") for pg in set(referenced[u]))
    )
    vis_ratio = (numbers_visible / len(units)) if units else 1.0
    if units and vis_ratio < 0.9:
        findings.append(
            {
                "level": "WARN",
                "page": "-",
                "check": "visible-number-coverage",
                "msg": f"仅 {vis_ratio:.0%} 的单元在其被引用页面的文字里带可见编号；"
                "其余条目读者只能靠锚点跳，按编号检索会找不到",
            }
        )

    print("=" * 68)
    print(f"索引覆盖检查  {root}")
    print(f"  知识单元 {len(units)} · 已被引用 {len(units) - len(orphans)} · 覆盖率 {coverage:.1%}"
          f" · 编号可见覆盖 {numbers_visible}/{len(units)} = {vis_ratio:.1%}")
    print("=" * 68)
    for f in findings:
        mark = "✗" if f["level"] == "FAIL" else "!"
        print(f"  {mark} [{f['check']}] {f['page']}: {f['msg']}")
    if not findings:
        print("  ✓ 全部通过")
    print("-" * 68)
    print(f"结果：FAIL {len(fails)} · WARN {len(warns)}")

    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "dir": str(root),
                    "units": len(units),
                    "coverage": coverage,
                    "orphans": sorted(orphans),
                    "fail": len(fails),
                    "warn": len(warns),
                    "findings": findings,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"JSON 已写入 {args.json}")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
