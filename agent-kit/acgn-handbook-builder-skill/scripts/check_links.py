#!/usr/bin/env python3
"""ACGN 手册站内链接与锚点检查。

只依赖 Python 3 标准库。

检查：
  - 站内 href 指向的文件是否存在
  - 页内 / 跨页锚点 #id 是否真实存在
  - <img src> / <script src> / <link href> 等资源路径是否存在
  - 是否使用了绝对本地路径（应全部相对路径）
  - 外链只登记不请求（避免把环境限流误判为链接失效）

用法：
    python3 check_links.py <handbook-dir> [--json out.json]

退出码：0 全通过 / 1 有 FAIL / 2 参数或目录错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.resources: list[tuple[str, str]] = []
        self.ids: set[str] = set()
        self.names: set[str] = set()

    def handle_starttag(self, tag: str, attrs_list) -> None:
        attrs = dict(attrs_list)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a":
            if attrs.get("name"):
                self.names.add(attrs["name"])
            if attrs.get("href"):
                self.links.append(attrs["href"])
        elif tag == "img" and attrs.get("src"):
            self.resources.append(("img", attrs["src"]))
        elif tag == "script" and attrs.get("src"):
            self.resources.append(("script", attrs["src"]))
        elif tag == "link" and attrs.get("href"):
            self.resources.append(("link", attrs["href"]))
        elif tag == "source" and attrs.get("src"):
            self.resources.append(("source", attrs["src"]))
        elif tag == "use" and attrs.get("href"):
            self.resources.append(("use", attrs["href"]))


def is_external(url: str) -> bool:
    return bool(urlparse(url).scheme) or url.startswith("//")


def main() -> int:
    ap = argparse.ArgumentParser(description="ACGN 手册链接与锚点检查")
    ap.add_argument("dir")
    ap.add_argument("--json")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2

    pages = sorted(root.glob("*.html"))
    if not pages:
        print(f"[错误] {root} 下没有 .html 页面", file=sys.stderr)
        return 2

    # 先建立全站 id 表
    page_ids: dict[str, set[str]] = {}
    parsed: dict[str, LinkParser] = {}
    for p in pages:
        lp = LinkParser()
        lp.feed(p.read_text(encoding="utf-8", errors="replace"))
        lp.close()
        parsed[p.name] = lp
        page_ids[p.name] = lp.ids | lp.names

    findings: list[dict] = []
    internal_count = 0
    external: list[tuple[str, str]] = []

    for p in pages:
        rel = p.name
        lp = parsed[rel]

        for href in lp.links:
            href = href.strip()
            if not href or href.startswith(("mailto:", "tel:", "javascript:")):
                continue
            if is_external(href):
                external.append((rel, href))
                continue
            internal_count += 1

            if href.startswith("/"):
                findings.append(
                    {"level": "FAIL", "page": rel, "check": "abs-path", "msg": f"使用绝对路径「{href}」，应改相对路径"}
                )
                continue

            frag = ""
            target = href
            if "#" in href:
                target, frag = href.split("#", 1)
            target = unquote(target)
            frag = unquote(frag)

            if target == "":
                if frag and frag not in page_ids[rel]:
                    findings.append(
                        {"level": "FAIL", "page": rel, "check": "anchor", "msg": f"页内锚点 #{frag} 不存在"}
                    )
                continue

            tpath = (p.parent / target).resolve()
            try:
                tpath.relative_to(root)
            except ValueError:
                findings.append(
                    {"level": "FAIL", "page": rel, "check": "escape", "msg": f"链接「{href}」指向手册目录之外"}
                )
                continue
            if not tpath.exists():
                findings.append(
                    {"level": "FAIL", "page": rel, "check": "dead-link", "msg": f"链接目标不存在：{href}"}
                )
                continue
            if frag:
                tname = tpath.name
                if tname in page_ids:
                    if frag not in page_ids[tname]:
                        findings.append(
                            {
                                "level": "FAIL",
                                "page": rel,
                                "check": "anchor",
                                "msg": f"跨页锚点不存在：{target}#{frag}",
                            }
                        )
                else:
                    findings.append(
                        {"level": "WARN", "page": rel, "check": "anchor", "msg": f"无法校验非页面目标的锚点：{href}"}
                    )

        for kind, src in lp.resources:
            src = src.strip()
            if not src or src.startswith(("data:", "#")):
                continue
            if is_external(src):
                external.append((rel, src))
                continue
            if src.startswith("/"):
                findings.append(
                    {"level": "FAIL", "page": rel, "check": "abs-path", "msg": f"{kind} 使用绝对路径「{src}」"}
                )
                continue
            rpath = (p.parent / unquote(src.split("?")[0].split("#")[0])).resolve()
            if not rpath.exists():
                findings.append(
                    {"level": "FAIL", "page": rel, "check": "dead-resource", "msg": f"{kind} 资源不存在：{src}"}
                )

    fails = [f for f in findings if f["level"] == "FAIL"]
    warns = [f for f in findings if f["level"] == "WARN"]

    print("=" * 68)
    print(f"链接检查  {root}")
    print(f"  页面 {len(pages)} · 站内链接 {internal_count} · 外链 {len(external)}（只登记，不请求）")
    print("=" * 68)
    for f in findings:
        mark = "✗" if f["level"] == "FAIL" else "!"
        print(f"  {mark} [{f['check']}] {f['page']}: {f['msg']}")
    if not findings:
        print("  ✓ 全部通过")
    print("-" * 68)
    print(f"结果：FAIL {len(fails)} · WARN {len(warns)}")
    print("提示：外链有效性不在本脚本判定范围——沙盒 IP 常被反爬限流，")
    print("      单次状态码不足以判定链接失效，见 references/research-and-sources.md 第 6 节。")

    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "dir": str(root),
                    "internal_links": internal_count,
                    "external_links": [{"page": a, "url": b} for a, b in external],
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
