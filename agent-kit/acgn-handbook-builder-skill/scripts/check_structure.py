#!/usr/bin/env python3
"""ACGN 手册静态结构检查。

只依赖 Python 3 标准库，任何环境都能运行。

检查项（对应 references/validation-playbook.md 检查矩阵的第 1-7、12 项）：
  1. 页面数、知识单元数、编号唯一性（页内 + 跨页）
  2. HTML 可解析、单 h1、标题层级不跳级、异常字符
  3. 每页单 main、skip link、多 nav 各有 aria-label、<html lang>
  4. 可信度标签存在且取值合法
  5. CSS 陷阱：裸 1fr、只用 opacity:0 隐藏、缺 focus-visible
     5b. 常驻顶栏与滚动偏移：有 sticky/fixed 顶栏却没写 scroll-padding-top / scroll-margin-top，
         或同时写了两份顶栏高度导致双重叠加偏下（第 14 项的静态那一半；遮挡与过偏像素仍要运行时量）
  6. 单元编号在正文/索引里可见出现（不只有锚点）
  7. 横向滚动容器可聚焦、图表有文字降级、折叠控件契约
  7b. 缓存指纹：`?v=<md5>` 与文件内容一致，且全本各页用同一个
 12. CDN 版本锁定到小版本、单源白名单与单点按需加载、正文无施工 / TODO / 调试内容

用法：
    python3 check_structure.py <handbook-dir> [--json out.json]

退出码：0 全通过 / 1 有 FAIL / 2 参数或目录错误
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

VALID_CRED = {"confirmed", "in-work", "inferred", "disputed", "unverified"}

# 正文中不应出现的施工/调试痕迹
DIRT_PATTERNS = [
    (r"\bTODO\b", "TODO 标记"),
    (r"\bFIXME\b", "FIXME 标记"),
    (r"\bXXX\b", "XXX 标记"),
    (r"待补充|待完善|占位符|placeholder 内容", "占位文案"),
    (r"施工计划|构建计划|验证日志|checklist", "项目管理内容"),
    (r"console\.log\s*\(", "调试语句"),
    (r"lorem ipsum", "假文"),
]

# 编码错误 / 异常字符
BAD_CHARS = {
    "\ufffd": "U+FFFD 替换字符（编码错误）",
    "\u200b": "U+200B 零宽空格",
    "\xa0\xa0\xa0": "连续不间断空格",
}

# CDN 规范（方案 B）：
# - 字体/样式 CDN：统一 fonts.googleapis.com，仅在 _shared/style.css 顶部 @import 引入
# - JS 库 CDN：主源 cdn.jsdelivr.net，可选同构镜像 fastly.jsdelivr.net 兜底，
#   仅在 _shared/script.js 顶部常量表集中声明并按需动态加载
ALLOWED_FONT_CDN_HOSTS = {"fonts.googleapis.com", "fonts.gstatic.com"}
ALLOWED_JS_CDN_HOSTS = {"cdn.jsdelivr.net", "fastly.jsdelivr.net"}
KNOWN_CDN_HOST_RE = re.compile(
    r"^(?:fonts\.(?:googleapis|gstatic|loli)\.net|fonts\.googleapis\.com|fonts\.gstatic\.com|"
    r"use\.typekit\.net|ajax\.googleapis\.com|code\.jquery\.com|"
    r"(?:cdn|fastly|gcore|testingcf)\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com|"
    r"cdn\.staticfile\.(?:org|net)|cdn\.bootcdn\.net|cdn\.bootcss\.com|"
    r"lib\.baomitu\.com|npm\.elemecdn\.com|registry\.npmmirror\.com|"
    r"esm\.sh|cdn\.skypack\.dev|ga\.jspm\.io|cdn\.tailwindcss\.com|cdn\.[^/]+)$",
    re.I,
)
URL_RE = re.compile(r"""https?://[^\s"'<>()`]+""", re.I)
CDN_UNPINNED = re.compile(
    r"""https?://[^/"'\s)<>]*?(?:cdn|unpkg|jsdelivr|esm\.sh|skypack)[^/"'\s)<>]*[^"'\s)<>]*?@(\d+(?:\.\d+)?|latest)(?=["'/\s)<>]|\.(?:min|js|mjs|css)\b)""",
    re.I,
)


def strip_js_comments(text: str) -> str:
    """去掉 JS 的 // 与 /* */ 注释，同时保留字符串字面量里的 https://。"""
    return re.sub(
        r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/""",
        lambda m: m.group(1) if m.group(1) is not None else "",
        text,
        flags=re.S,
    )


def _url_host(url: str) -> str:
    m = re.match(r"https?://([^/:?#]+)", url, re.I)
    return m.group(1).lower() if m else ""


def _is_cdn_host(host: str) -> bool:
    return bool(host and KNOWN_CDN_HOST_RE.fullmatch(host))


def check_cdn_in_html(raw: str, rel: str) -> list[dict]:
    """检查单个 HTML 页面里的 CDN 锁版、源白名单与分散写法（忽略普通 <a> 参考外链）。"""
    findings: list[dict] = []
    seen_pin: set[str] = set()
    seen_src: set[str] = set()
    scattered_font = False
    scattered_js = False

    cleaned = re.sub(r"<!--.*?-->", "", raw, flags=re.S)

    def inspect_url(url: str, kind: str) -> None:
        nonlocal scattered_font, scattered_js
        host = _url_host(url)
        if not host:
            return
        pm = CDN_UNPINNED.search(url)
        if pm and pm.group(0) not in seen_pin:
            seen_pin.add(pm.group(0))
            findings.append(
                {
                    "level": "FAIL",
                    "page": rel,
                    "check": "cdn-pin",
                    "msg": f"CDN 只锁到 @{pm.group(1)}，应锁到三位具体小版本（如 @6.1.0）",
                }
            )
        if kind == "font":
            if _is_cdn_host(host):
                scattered_font = True
                if host not in ALLOWED_FONT_CDN_HOSTS and host not in ALLOWED_JS_CDN_HOSTS and host not in seen_src:
                    seen_src.add(host)
                    findings.append(
                        {
                            "level": "WARN",
                            "page": rel,
                            "check": "cdn-source",
                            "msg": f"字体/样式 CDN 源「{host}」不在白名单（统一用 fonts.googleapis.com；npm 样式用 cdn.jsdelivr.net / fastly.jsdelivr.net）",
                        }
                    )
        else:
            if _is_cdn_host(host):
                scattered_js = True
                if host not in ALLOWED_JS_CDN_HOSTS and host not in seen_src:
                    seen_src.add(host)
                    findings.append(
                        {
                            "level": "WARN",
                            "page": rel,
                            "check": "cdn-source",
                            "msg": f"JS CDN 源「{host}」不在白名单（方案 B：主源 cdn.jsdelivr.net，可选同构镜像 fastly.jsdelivr.net；禁用 unpkg/staticfile 等）",
                        }
                    )

    # 1) <link rel="stylesheet|preconnect|preload" href="https://...">
    for m in re.finditer(r"<link\b[^>]*>", cleaned, re.I):
        tag = m.group(0)
        rel_m = re.search(r"""\brel\s*=\s*["']([^"']+)["']""", tag, re.I)
        href_m = re.search(r"""\bhref\s*=\s*["'](https?://[^"']+)["']""", tag, re.I)
        if not href_m:
            continue
        rel_val = (rel_m.group(1) if rel_m else "").lower()
        if any(k in rel_val for k in ("stylesheet", "preconnect", "dns-prefetch", "preload")):
            u = href_m.group(1)
            h = _url_host(u)
            inspect_url(u, "font" if "font" in h or "typekit" in h or "stylesheet" in rel_val else "js")

    # 2) <script src="https://...">
    for m in re.finditer(r"""<script\b[^>]*\bsrc\s*=\s*["'](https?://[^"']+)["'][^>]*>""", cleaned, re.I):
        inspect_url(m.group(1), "js")

    # 3) 内联 <style> 的 @import / url(https://...)
    for sm in re.finditer(r"<style\b[^>]*>(.*?)</style>", cleaned, re.I | re.S):
        css_body = strip_comments(sm.group(1))
        for um in URL_RE.finditer(css_body):
            u = um.group(0).rstrip(".,;)")
            if "w3.org" not in u:
                inspect_url(u, "font")

    # 4) 内联 <script>（无 src）里的 import / 外部 CDN URL 字符串
    for sm in re.finditer(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>", cleaned, re.I | re.S):
        js_body = strip_js_comments(sm.group(1))
        for um in URL_RE.finditer(js_body):
            u = um.group(0).rstrip(".,;)")
            if _is_cdn_host(_url_host(u)):
                inspect_url(u, "js")

    if scattered_font:
        findings.append(
            {
                "level": "WARN",
                "page": rel,
                "check": "cdn-scattered",
                "msg": "HTML 内分散写了外部字体/样式 CDN（<link> 或内联 @import），应统一收进 _shared/style.css 顶部单条 @import",
            }
        )
    if scattered_js:
        findings.append(
            {
                "level": "WARN",
                "page": rel,
                "check": "cdn-scattered",
                "msg": "HTML 内分散写了外部 JS CDN（<script src> 或内联 import/URL），应统一收进 _shared/script.js 顶部常量表并按需动态加载",
            }
        )
    return findings


def check_cdn_in_shared(css_files: list[Path], js_files: list[Path], root: Path) -> list[dict]:
    """检查 _shared/*.css 与 _shared/*.js 中的 CDN 锁版与源白名单。"""
    findings: list[dict] = []
    for f in css_files:
        rel = str(f.relative_to(root))
        text = strip_comments(f.read_text(encoding="utf-8", errors="replace"))
        seen_src: set[str] = set()
        seen_pin: set[str] = set()
        for um in URL_RE.finditer(text):
            u = um.group(0).rstrip(".,;)")
            if "w3.org" in u:
                continue
            host = _url_host(u)
            pm = CDN_UNPINNED.search(u)
            if pm and pm.group(0) not in seen_pin:
                seen_pin.add(pm.group(0))
                findings.append(
                    {
                        "level": "FAIL",
                        "page": rel,
                        "check": "cdn-pin",
                        "msg": f"CDN 只锁到 @{pm.group(1)}，应锁到三位具体小版本（如 @6.1.0）",
                    }
                )
            if _is_cdn_host(host) and host not in ALLOWED_FONT_CDN_HOSTS and host not in ALLOWED_JS_CDN_HOSTS and host not in seen_src:
                seen_src.add(host)
                findings.append(
                    {
                        "level": "WARN",
                        "page": rel,
                        "check": "cdn-source",
                        "msg": f"样式 CDN 源「{host}」不在白名单（字体统一用 fonts.googleapis.com）",
                    }
                )
    for f in js_files:
        rel = str(f.relative_to(root))
        text = strip_js_comments(f.read_text(encoding="utf-8", errors="replace"))
        seen_src = set()
        seen_pin = set()
        for um in URL_RE.finditer(text):
            u = um.group(0).rstrip(".,;)")
            host = _url_host(u)
            if not _is_cdn_host(host):
                continue
            pm = CDN_UNPINNED.search(u)
            if pm and pm.group(0) not in seen_pin:
                seen_pin.add(pm.group(0))
                findings.append(
                    {
                        "level": "FAIL",
                        "page": rel,
                        "check": "cdn-pin",
                        "msg": f"CDN 只锁到 @{pm.group(1)}，应锁到三位具体小版本（如 @6.1.0）",
                    }
                )
            if host not in ALLOWED_JS_CDN_HOSTS and host not in seen_src:
                seen_src.add(host)
                findings.append(
                    {
                        "level": "WARN",
                        "page": rel,
                        "check": "cdn-source",
                        "msg": f"JS CDN 源「{host}」不在白名单（方案 B：主源 cdn.jsdelivr.net，可选同构镜像 fastly.jsdelivr.net）",
                    }
                )
    return findings


class PageParser(HTMLParser):
    """收集一页的结构信息。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.headings: list[tuple[int, str]] = []
        self.ids: list[str] = []
        self.mains = 0
        self.navs: list[dict] = []
        self.skip_links: list[str] = []
        self.creds: list[str] = []
        self.scroll_containers: list[dict] = []
        self.charts: list[dict] = []
        self.parse_error: str | None = None
        self._h_stack: list[int] = []
        self._current_h: int | None = None
        self._text_buf: list[str] = []
        self._first_a_href: str | None = None
        self._a_count = 0

    def handle_starttag(self, tag: str, attrs_list) -> None:
        attrs = dict(attrs_list)
        if "id" in attrs and attrs["id"]:
            self.ids.append(attrs["id"])
        if tag == "main":
            self.mains += 1
        elif tag == "nav":
            self.navs.append({"label": attrs.get("aria-label") or attrs.get("aria-labelledby")})
        elif tag == "a":
            self._a_count += 1
            href = attrs.get("href", "")
            cls = attrs.get("class", "")
            if self._a_count <= 3 and (href.startswith("#") and ("skip" in cls.lower() or "skip" in (attrs.get("id") or "").lower())):
                self.skip_links.append(href)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._current_h = int(tag[1])
            self._text_buf = []
        if "data-cred" in attrs:
            self.creds.append(attrs["data-cred"] or "")
        cls = attrs.get("class", "")
        if "scroll-x" in cls or attrs.get("data-scroll-x") is not None:
            self.scroll_containers.append(
                {"tabindex": attrs.get("tabindex"), "role": attrs.get("role"), "label": attrs.get("aria-label")}
            )
        if "chart" in cls and "fallback" not in cls:
            self.charts.append({"class": cls, "id": attrs.get("id")})

    def handle_endtag(self, tag: str) -> None:
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._current_h is not None:
            self.headings.append((self._current_h, "".join(self._text_buf).strip()[:60]))
            self._current_h = None
            self._text_buf = []

    def handle_data(self, data: str) -> None:
        if self._current_h is not None:
            self._text_buf.append(data)


def strip_comments(css: str) -> str:
    """去掉 CSS 注释——否则注释里提到 `scroll-padding-top` 会骗过检查。"""
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.S)


def strip_non_content(html: str) -> str:
    """去掉 script/style/注释，得到近似正文，用于脏内容扫描。"""
    html = re.sub(r"<script\b.*?</script>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<style\b.*?</style>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<!--.*?-->", " ", html, flags=re.S)
    return html


def visible_text(html: str) -> str:
    """近似「用户能读到的文字」：在 strip_non_content 基础上去掉标签与属性。

    编号可见性必须在这里查，而不是在源码里查——`id="m-014"` 也含 `m-014`，
    用源码判定会把「只有锚点、正文找不到编号」的缺陷读成通过。
    """
    text = re.sub(r"<[^>]+>", " ", strip_non_content(html))
    return re.sub(r"\s+", " ", text)



# 运行时降级的识别线索：脚本里出现「加载失败 → 隐藏图 → 插入文字」这个意图
RUNTIME_DEGRADE_RE = re.compile(
    r"(catch|onerror|error)\s*\([^)]*\)\s*\{[^{}]*(hidden|display\s*=\s*['\"]none|classList\.add\(\s*['\"][^'\"]*fallback)",
    re.I | re.S,
)
DEGRADE_TEXT_RE = re.compile(r"(未就绪|无法渲染|加载失败|离线|请阅下方|文字版|图暂不可用)", re.I)


def has_chart_degradation(raw: str) -> bool:
    """图表是否有「库挂了读者仍能读到内容」的降级路径。

    静态容器只是三种合法形态之一；把判据写死成类名会把「脚本运行时降级」
    和「图表旁边本来就有说明文字」都误判成缺陷，然后逼着人去插一个 hidden div 骗过脚本。
    """
    if "chart-fallback" in raw:
        return True
    body = strip_non_content(raw)
    # ② 运行时降级：页面里既有「失败处理」又有「降级文案」
    if RUNTIME_DEGRADE_RE.search(raw) and DEGRADE_TEXT_RE.search(body):
        return True
    # ③ 相邻说明：图表容器所在小节里已有 figcaption / 说明段
    if re.search(r"<figcaption\b[^>]*>[^<]{20,}", body, re.I):
        return True
    return False


def check_page(path: Path, rel: str) -> tuple[list[dict], PageParser]:
    findings: list[dict] = []
    raw = path.read_text(encoding="utf-8", errors="replace")

    parser = PageParser()
    try:
        parser.feed(raw)
        parser.close()
    except Exception as exc:  # noqa: BLE001
        findings.append({"level": "FAIL", "page": rel, "check": "html-parse", "msg": f"HTML 解析失败：{exc}"})
        return findings, parser

    # --- 单 main ---
    if parser.mains != 1:
        findings.append(
            {"level": "FAIL", "page": rel, "check": "single-main", "msg": f"应恰好 1 个 <main>，实际 {parser.mains} 个"}
        )

    # --- skip link ---
    if not parser.skip_links:
        if not re.search(r'href="#main"', raw, re.I):
            findings.append(
                {"level": "FAIL", "page": rel, "check": "skip-link", "msg": '未找到指向 #main 的 skip link'}
            )

    # --- 多 nav 需各有 label ---
    if len(parser.navs) > 1:
        unlabeled = [i for i, n in enumerate(parser.navs) if not n["label"]]
        if unlabeled:
            findings.append(
                {
                    "level": "FAIL",
                    "page": rel,
                    "check": "nav-label",
                    "msg": f"{len(parser.navs)} 个 <nav>，其中第 {unlabeled} 个缺 aria-label",
                }
            )
        labels = [n["label"] for n in parser.navs if n["label"]]
        if len(labels) != len(set(labels)):
            findings.append(
                {"level": "FAIL", "page": rel, "check": "nav-label", "msg": f"多个 <nav> 的 aria-label 重复：{labels}"}
            )

    # --- 标题层级 ---
    h1s = [h for h in parser.headings if h[0] == 1]
    if len(h1s) != 1:
        findings.append(
            {"level": "FAIL", "page": rel, "check": "heading-h1", "msg": f"应恰好 1 个 h1，实际 {len(h1s)} 个"}
        )
    prev = None
    for lvl, text in parser.headings:
        if prev is not None and lvl > prev + 1:
            findings.append(
                {
                    "level": "FAIL",
                    "page": rel,
                    "check": "heading-skip",
                    "msg": f"标题层级跳级 h{prev} → h{lvl}（「{text}」）",
                }
            )
        prev = lvl

    # --- 语言标注 ---
    if not re.search(r"<html[^>]*\blang\s*=", raw, re.I):
        findings.append(
            {"level": "FAIL", "page": rel, "check": "html-lang", "msg": "<html> 缺 lang 属性，朗读引擎无法选音与断词"}
        )

    # --- 折叠控件契约：JS 依赖 aria-controls 找面板，缺了就静默失效 ---
    for m in re.finditer(r"<(button|a)\b[^>]*data-disclosure[^>]*>", raw, re.I):
        tag = m.group(0)
        for need in ("aria-controls", "aria-expanded"):
            if need not in tag:
                findings.append(
                    {
                        "level": "FAIL",
                        "page": rel,
                        "check": "disclosure-contract",
                        "msg": f"data-disclosure 控件缺 {need}，共享脚本会静默跳过它",
                    }
                )

    # --- 页内重复 id ---
    dupes = {i for i in parser.ids if parser.ids.count(i) > 1}
    if dupes:
        findings.append(
            {"level": "FAIL", "page": rel, "check": "dup-id", "msg": f"页内重复 id：{sorted(dupes)}"}
        )

    # --- 可信度标签取值 ---
    for c in parser.creds:
        if c not in VALID_CRED:
            findings.append(
                {
                    "level": "FAIL",
                    "page": rel,
                    "check": "cred-value",
                    "msg": f"非法 data-cred 取值「{c}」，合法值：{sorted(VALID_CRED)}",
                }
            )

    # --- 横向滚动容器可聚焦 ---
    for sc in parser.scroll_containers:
        if sc["tabindex"] != "0":
            findings.append(
                {
                    "level": "FAIL",
                    "page": rel,
                    "check": "scroll-focusable",
                    "msg": '横向滚动容器缺 tabindex="0"，键盘用户无法滚动查看',
                }
            )
        if not sc["label"]:
            findings.append(
                {"level": "WARN", "page": rel, "check": "scroll-label", "msg": "横向滚动容器缺 aria-label"}
            )

    # --- 异常字符 ---
    for ch, desc in BAD_CHARS.items():
        if ch in raw:
            findings.append({"level": "FAIL", "page": rel, "check": "bad-char", "msg": f"含{desc}"})

    # --- 施工/调试痕迹（正文） ---
    body = strip_non_content(raw)
    for pat, desc in DIRT_PATTERNS:
        m = re.search(pat, body, re.I)
        if m:
            findings.append(
                {"level": "FAIL", "page": rel, "check": "dirt", "msg": f"正文含{desc}：…{m.group(0)}…"}
            )

    # --- CDN 版本锁定、源白名单与单点加载 ---
    findings.extend(check_cdn_in_html(raw, rel))

    # --- 图表需有文字降级 ---
    # 判「库挂掉时读者还能不能读到内容」，所以接受三种等价形态，不写死一种类名：
    #   ① 静态文字降级容器：.chart-fallback（骨架推荐写法）
    #   ② 运行时降级：共享脚本在加载失败时把图隐藏并插入可读文字
    #      （cells-at-work 的 initMermaid().catch(...) 就是这类，源码里没有 .chart-fallback）
    #   ③ 相邻说明：图表同节内已有 figcaption/说明段，失败时读者仍能读到要点
    # 只认 ① 会把 ②③ 误报成缺陷——实测 cells-at-work 的 1 条就是这么来的。
    if parser.charts and not has_chart_degradation(raw):
        findings.append(
            {
                "level": "WARN",
                "page": rel,
                "check": "chart-fallback",
                "msg": f"有 {len(parser.charts)} 个图表容器，未找到静态/运行时可识别的文字降级"
                       "（.chart-fallback / 脚本降级 / 图表说明段）",
            }
        )

    return findings, parser


TOPBAR_STICKY = re.compile(r"position\s*:\s*(?:-webkit-)?(?:sticky|fixed)", re.I)
# 只认「名字就说明它是条横幅」的最右端复合选择器（`.site-head` / `.labbar` / `header`），
# 侧栏一类（side/left/right-bar）显式排掉；认不出的名字一律不判，漏掉的交给运行时那一步。
TOPBAR_TAIL = re.compile(
    r"^(?!.*(?:side|left|right)bar$)(?:[\w-]*)?(?:head|header|masthead|topbar|banner|navbar|bar|nav|menu)$", re.I
)


def _is_topbar_selector(sel: str) -> bool:
    tail = re.sub(r"\[[^\]]*\]", " ", sel).replace(">", " ").replace("+", " ").replace("~", " ").split()
    if not tail:
        return False
    return bool(TOPBAR_TAIL.fullmatch(tail[-1].lstrip("#.")))


def check_scroll_offset(css_text: str, js_text: str = "") -> list[dict]:
    """常驻顶栏与滚动偏移（规则 02 §7.6b、检查矩阵第 14 项的静态那一半）。

    sticky / fixed 且贴在视口上沿的顶栏，会把锚点跳转的目标和 Tab / Shift+Tab 的焦点落点
    整块盖住——浏览器对齐的是「视口上沿」而不是「顶栏下沿」。静态层只判「有没有为顶栏留出
    偏移」，遮挡像素量不准（那归 browser_audit.mjs 的 topbar-occlusion / topbar-focus-occlusion）。
    """
    findings: list[dict] = []
    bar_sel = None
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css_text):
        sel, block = m.group(1).strip().splitlines()[-1].strip(), m.group(2)
        if not TOPBAR_STICKY.search(block) or not _is_topbar_selector(sel):
            continue
        # 贴顶判据：top 缺失 / 为 0 / 很小（inset 简写同理）。侧栏与抽屉常写
        # `top: calc(var(--header-height) + 1rem)`，折不出小数值就不当顶栏——宁可漏判，
        # 误报比漏报更糟：漏掉的由运行时那一层兜。
        anchored = re.search(r"(?:top|inset-block-start)\s*:\s*(0|0?\.\d+(?:rem|em|px))\b", block, re.I)
        inset_all = re.search(r"inset(?:-block)?\s*:\s*0\b", block, re.I)
        if not (anchored or inset_all):
            continue
        bar_sel = sel[:40]
        break
    if not bar_sel:
        return findings

    OFFSET = re.compile(r"scroll-(padding|margin)(?:-top|-block-start)?\s*:\s*([^;}]+)", re.I)
    VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)", re.I)
    decls = OFFSET.findall(css_text)

    def declared(name: str):
        m = re.search(re.escape(name) + r"\s*:\s*([^;}]+)", css_text, re.I)
        return m.group(1).strip() if m else None

    def zeroish(v: str) -> bool:
        return bool(re.fullmatch(r"0(\.0+)?(px|rem|em)?", (v or "").strip().lower() or "0"))

    def real_value(v: str, depth: int = 0) -> bool:
        """声明值是否真的让开了一点：`scroll-padding-top: var(--topbar-h)` 而变量还是 0 → 等于没写。"""
        v = (v or "").strip()
        if not v:
            return False
        if depth < 3:
            for name, fallback in VAR.findall(v):
                if real_value(declared(name) or fallback, depth + 1):
                    return True
        body = re.sub(r"calc\(([^)]*)\)", r"\1", VAR.sub("0", v))
        nums = re.findall(r"-?\d*\.?\d+", body)
        return bool(nums) and not all(zeroish(n) for n in nums)

    def approx_px(v: str, depth: int = 0) -> float:
        """粗估偏移值的像素大小（px=1, rem/em=16），用于识别与 scroll-padding-top 重复叠加的整份顶栏高。"""
        v = (v or "").strip()
        if not v or depth > 3:
            return 0.0
        total = 0.0
        for name, fallback in VAR.findall(v):
            total += approx_px(declared(name) or fallback or "", depth + 1)
        body = VAR.sub("", v)
        for num_s, unit in re.findall(r"(\d*\.?\d+)\s*(px|rem|em)\b", body, re.I):
            n = float(num_s)
            total += n if unit.lower() == "px" else n * 16.0
        return total

    HEADER_VAR_RE = re.compile(
        r"--(?:[\w-]*(?:topbar|header|head-h|bar-h|bar-height|nav-h|total-offset|sticky)[\w-]*)",
        re.I,
    )

    if any(kind == "padding" and real_value(v) for kind, v in decls):
        # 检查是否同时在目标上写了大额 scroll-margin-top（规范为相加而非取 max()，会导致落点双倍偏下）
        dup_vals: list[str] = []
        for kind, v in decls:
            if kind != "margin" or not real_value(v):
                continue
            if HEADER_VAR_RE.search(v) or approx_px(v) >= 32.0:
                sv = v.strip()
                if sv not in dup_vals:
                    dup_vals.append(sv)
        if dup_vals:
            findings.append(
                {
                    "level": "WARN",
                    "page": "样式表",
                    "check": "topbar-double-offset",
                    "msg": (
                        f"常驻顶栏「{bar_sel}」已设置 scroll-padding-top，同时又在目标上写了大额 "
                        f"scroll-margin-top（{', '.join(dup_vals[:3])}）：CSS 规范下两者是相加而非取 max()，"
                        "会导致锚点跳转落点双倍偏下、露出上方无关内容。统一只保留 html { scroll-padding-top } "
                        "作为单一偏移源（若个别目标确需额外呼吸位，仅写 ≤1rem 的小增量）"
                    ),
                }
            )
        return findings   # 容器级偏移在且不为 0：锚点跳转与焦点滚动都吃它

    stale = sorted({name for _k, v in decls for name, _f in VAR.findall(v) if zeroish(declared(name) or "")})
    hint = (
        "；另外 " + "、".join(f"`{n}`" for n in stale) + " 还写着 0，顶栏一吸顶它就该有实测高度"
        if stale
        else ""
    )
    if any(kind == "margin" and real_value(v) for kind, v in decls):
        findings.append(
            {
                "level": "WARN",
                "page": "样式表",
                "check": "topbar-focus-offset",
                "msg": (
                    f"常驻顶栏「{bar_sel}」只在目标上写了 scroll-margin-top：锚点跳转能躲开，"
                    "Tab / Shift+Tab 的焦点滚动躲不开——焦点滚动只认获得焦点那个元素自己的 scroll-margin，"
                    "写在祖先上无效（实测见 04 §4）。补一行 `html { scroll-padding-top: … }`" + hint
                ),
            }
        )
        return findings

    if decls:
        findings.append(
            {
                "level": "WARN",
                "page": "样式表",
                "check": "topbar-zero-offset",
                "msg": (
                    f"常驻顶栏「{bar_sel}」已吸顶，偏移声明却全落在 0 上"
                    + ("（" + "、".join(f"`{n}` = 0" for n in stale) + "）" if stale else "")
                    + "。把顶栏实测高度填进变量或直接写数值，窄屏换行变高就在断点里再写一档；"
                    "记得让 `html { scroll-padding-top }` 承接——焦点滚动不认目标自己的 scroll-margin"
                ),
            }
        )
        return findings

    extra = "；脚本还自己调了 scrollIntoView()，那更得显式减掉实测顶栏高" if "scrollIntoView" in js_text else ""
    findings.append(
        {
            "level": "WARN",
            "page": "样式表",
            "check": "topbar-scroll-offset",
            "msg": (
                f"常驻顶栏「{bar_sel}」贴住视口上沿，却没有 scroll-padding-top / scroll-margin-top："
                "点目录跳转与 Shift+Tab 回跳的落点会被它整块盖住（键盘用户以为按键失灵）。"
                "补 `html { scroll-padding-top: calc(顶栏高 + 余量) }`，顶栏在窄屏换行变高时只改这一个值"
                + extra
            ),
        }
    )
    return findings


def _strip_keyframes(css: str) -> str:
    """移除 @keyframes（含厂商前缀）块，避免把入场动画起始帧 opacity:0 误报为隐藏元素。"""
    out: list[str] = []
    pos = 0
    for m in re.finditer(r"@(?:-[a-z]+-)?keyframes\b[^{]*\{", css, re.I):
        if m.start() < pos:
            continue
        out.append(css[pos : m.start()])
        depth = 1
        i = m.end()
        while i < len(css) and depth > 0:
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                depth -= 1
            i += 1
        pos = i
    out.append(css[pos:])
    return "".join(out)


def check_css(css_files: list[Path], root: Path) -> list[dict]:
    findings: list[dict] = []
    for f in css_files:
        rel = str(f.relative_to(root))
        raw_css = f.read_text(encoding="utf-8", errors="replace")
        # 去掉注释再检查——否则「注释里提到 focus-visible」会骗过检查
        text = strip_comments(raw_css)   # 去注释后再查——否则「注释里提到 focus-visible」会骗过检查
        # 裸 1fr（排除已写 minmax 的）
        for m in re.finditer(r"grid-template-columns\s*:\s*([^;{}]+)", text, re.I):
            decl = m.group(1)
            if re.search(r"(?<!minmax\(0,\s)\b\d*\.?\d*fr\b", decl) and "minmax(0" not in decl:
                findings.append(
                    {
                        "level": "WARN",
                        "page": rel,
                        "check": "grid-1fr",
                        "msg": f"裸 fr 轨道「{decl.strip()[:60]}」，宽内容可能撑出页面级横向滚动，建议 minmax(0, 1fr)",
                    }
                )
        # 只用 opacity:0 隐藏（跳过 @keyframes 动画关键帧，且排除 0.x 半透明值）
        css_no_kf = _strip_keyframes(text)
        for m in re.finditer(r"\{[^{}]*opacity\s*:\s*0(?:\.0+)?(?![.\d])[^{}]*\}", css_no_kf, re.I):
            block = m.group(0)
            if "visibility" not in block and "display" not in block:
                findings.append(
                    {
                        "level": "WARN",
                        "page": rel,
                        "check": "opacity-hide",
                        "msg": "仅用 opacity:0 隐藏，元素仍在 Tab 顺序中；需补 visibility:hidden 或 inert",
                    }
                )
        # focus-visible 是否存在
        if "focus-visible" not in text and f.name == "style.css":
            findings.append(
                {"level": "FAIL", "page": rel, "check": "focus-visible", "msg": "样式表未定义 :focus-visible 样式"}
            )
        # prefers-reduced-motion
        if "@keyframes" in text and "prefers-reduced-motion" not in text:
            findings.append(
                {
                    "level": "WARN",
                    "page": rel,
                    "check": "reduced-motion",
                    "msg": "定义了动画但未处理 prefers-reduced-motion",
                }
            )
    return findings


# ───────────────────────────────────────────────────────────────────────────
# 布局体征快照（.layout-vitals.json）
#
# 上面那个孤儿类基线解决不了「规则被删」这种情况：
# shinsekai 的 .stat-row 早就在基线里（它之前有规则，不是孤儿），
# 后来我把规则删了，基线里当然查不到——检查一片绿，事故就漏过去了。
#
# 换个方向：不看「有没有规则」，看「元素算出来的样子对不对」。
# 把每个手册里几类关键容器的计算样式（display / 列数 / 尺寸）存档，
# 之后任何一次改动让它们变样，就报 FAIL。
# 这条能直接抓住「四个并排方块塌成纵向堆叠」——display 从 grid 变 block、
# 子元素宽度从 171px 变成整行。
# ───────────────────────────────────────────────────────────────────────────
VITALS_SELECTORS = [
    # 指标条（章节页 / 首页都有，是最容易被误删的一类）
    ".stat-row", ".stat-card",
    # 卡片网格：各本的命名不同，全部列出——漏掉哪个，哪本就量不到体征
    ".panel-grid", ".arc-grid", ".cuisine-grid", ".grid-cards", ".volume-grid",
    ".feature-row", ".method-wrap", ".quicklink-grid", ".timeline-wrap",
    # 首屏容器
    ".hero", ".hero-inner", ".spread", ".specimen-hero", ".index-hero",
    ".record-hero", ".record-sheet", ".kekkai-rings", ".pl-panel",
    # 侧栏 / 导航栏
    ".slide-rail", ".pl-rail", ".meridian",
]
def collect_layout_vitals(root: Path, pages: list[str] | None = None) -> dict:
    """用浏览器量关键容器的计算样式。没有浏览器就返回空（不产出假结论）。

    必须扫**所有**页面，不能只看 index.html：
    .stat-row 是章节页的东西，index 上根本没有，只扫首页会量到空。
    使用 file:// 打开本地手册文件并自动探测 playwright 安装位置，不依赖外部 8080 服务。
    """
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        return {}
    targets = pages or sorted(p.name for p in root.glob("*.html"))

    pw_dir = None
    for base in (Path(__file__).resolve().parent, root, Path.cwd()):
        cur = base
        for _ in range(7):
            cand = cur / "node_modules" / "playwright"
            if cand.is_dir():
                pw_dir = str(cand.resolve())
                break
            if cur.parent == cur:
                break
            cur = cur.parent
        if pw_dir:
            break
    if not pw_dir:
        pw_dir = "playwright"

    script = r"""
const path = require('path');
const { pathToFileURL } = require('url');
let chromium;
try {
  ({ chromium } = require(process.argv[4]));
} catch {
  process.exit(2);
}
const sels = JSON.parse(process.argv[2]);
const targets = JSON.parse(process.argv[3]);
const rootDir = process.argv[5];
(async () => {
  const b = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
    args: ['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--disable-software-rasterizer'],
  });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const all = {};
  for (const t of targets) {
    const fileUrl = pathToFileURL(path.join(rootDir, t)).href;
    await p.goto(fileUrl, { waitUntil: 'load', timeout: 15000 });
    await p.waitForTimeout(120);
    const res = await p.evaluate((sels) => {
      const out = {};
      for (const s of sels) {
        const el = document.querySelector(s);
        if (!el) continue;
        const cs = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        out[s] = { display: cs.display,
                   cols: (cs.gridTemplateColumns || 'none').split(' ').filter(Boolean).length,
                   w: Math.round(r.width), h: Math.round(r.height) };
      }
      return out;
    }, sels);
    if (Object.keys(res).length) all[t] = res;
  }
  console.log(JSON.stringify(all));
  await b.close();
})().catch(() => process.exit(2));
"""
    js_path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as fh:
            fh.write(script)
            js_path = fh.name
        out = subprocess.run(
            [node, js_path, json.dumps(VITALS_SELECTORS),
             json.dumps(targets), pw_dir, str(root)],
            capture_output=True, text=True, timeout=180)
        Path(js_path).unlink(missing_ok=True)
        if out.returncode == 0 and out.stdout.strip():
            return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        if js_path:
            Path(js_path).unlink(missing_ok=True)
        return {}
    return {}


def check_layout_vitals(root: Path, vitals_file: Path) -> list[dict]:
    findings: list[dict] = []
    if not vitals_file.exists():
        return findings
    import json as _json
    base = _json.loads(vitals_file.read_text(encoding="utf-8"))
    now = collect_layout_vitals(root, sorted(base.keys()))
    if not now:
        findings.append({"level": "SKIP", "page": str(root.name), "check": "layout-vitals",
                         "msg": "没有浏览器或无站点服务，跳过布局体征比对（不是 PASS）"})
        return findings
    for page, sels in base.items():
        for sel, want in sels.items():
            got = now.get(page, {}).get(sel)
            if got is None:
                findings.append({"level": "FAIL", "page": f"{root.name}/{page}", "check": "layout-vitals",
                                 "msg": f"{sel} 曾经存在于该页，现在找不到了"})
                continue
            if got["display"] != want["display"] or abs(got["w"] - want["w"]) > 40:
                findings.append({"level": "FAIL", "page": f"{root.name}/{page}", "check": "layout-vitals",
                                 "msg": f"{sel} 布局变了：display {want['display']}→{got['display']}，"
                                        f"宽度 {want['w']}→{got['w']}px。确定是有意改动就重跑 --write-layout-vitals"})
    return findings


def check_cache_fingerprint(root: Path, pages: list[Path], raws: dict) -> list[dict]:
    """`?v=<md5 前 8 位>` 缓存指纹：页面上写的一定要等于样式表现在的内容。

    为什么要有这一条：改 CSS 而页面还引用旧指纹时，维护者看到的是新页面，
    用户看到的是旧样式——2026-12 因此被用户报过两次「样式丢了」，而所有静态检查全绿
    （它们只看页面结构，不看「页面引用的版本号对不对」）。

    纯标准库可判：读文件算 md5，比字符串。同样的指纹必须用在全本所有页面上——
    一页 81b06143、另一页 ce33fd25 意味着有人只改了一半。
    """
    findings: list[dict] = []
    pat = re.compile(r'(?:href|src)="([^"?]+)\?v=([0-9a-fA-F]{6,32})"')
    seen: dict[str, dict[str, str]] = {}
    for page in pages:
        rel = str(page.relative_to(root))
        for m in pat.finditer(raws.get(rel, "")):
            target, ver = m.group(1), m.group(2).lower()
            seen.setdefault(target, {})[rel] = ver
            asset = (page.parent / target).resolve()
            if not asset.is_file():
                findings.append({"level": "FAIL", "page": rel, "check": "cache-fingerprint",
                                 "msg": f"指纹指向的资源不存在：{target}?v={ver}"})
                continue
            real = hashlib.md5(asset.read_bytes()).hexdigest()[:len(ver)]
            if real != ver:
                findings.append({"level": "FAIL", "page": rel, "check": "cache-fingerprint",
                                 "msg": f"{target} 的指纹是 {ver}，文件实际是 {real}"
                                        f"（改了 CSS 没换指纹 = 用户会拿到旧样式）"})
    for target, by_page in seen.items():
        if len(set(by_page.values())) > 1:
            detail = "、".join(f"{p}={v}" for p, v in sorted(by_page.items())[:4])
            findings.append({"level": "FAIL", "page": str(root.name), "check": "cache-fingerprint",
                             "msg": f"{target} 在页面间的指纹不一致（{detail}）：只改了一半"})
    return findings


def check_orphan_classes(root: Path, css_files: list[Path]) -> list[dict]:
    """HTML 里用到的 class，在样式表里找不到任何规则。

    为什么要有这一条：2026-12 改 shinsekai-yori 首页首屏时，
    我把 .stat-row / .stat-card 整段 CSS 换成了新的 .kekkai-rings，
    但 .stat-row 不是首页专用——7 个章节页都在用。删掉之后它们
    失去 display:grid，四个数字块塌成一行一个的纵向堆叠，
    屏幕上是「数字变成竖排、右侧一大片空白」。
    静态检查当时全绿，因为这些检查只看 HTML、不看「CSS 删了会不会影响别的页面」。

    判据：只报「用了但一个规则都没有」的类。CSS 里有一半规则（比如只在
    hover 或 media query 里出现）也算存在——那种情况不会导致布局塌陷。
    另外排除常见工具类与状态类（is-*、has-* 等由 JS 切换的钩子）。
    """
    findings: list[dict] = []
    if not css_files:
        return findings
    css_text = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in css_files)
    # 必须把页面内联的 <style> 也算进来。第一次写这条检查时漏了这一步，
    # 结果是假阳性一片：shinsekai-yori 报出 23 个孤儿类，其中 quicklink-grid、
    # method-wrap、timeline-* 全都写在 index.html 的内联 <style> 里，
    # 实测 display 分别是 grid / grid / block——样式好好地在，只是不在 style.css 里。
    inline = []
    for page in sorted(root.glob("*.html")):
        raw = page.read_text(encoding="utf-8", errors="replace")
        inline.extend(re.findall(r"<style[^>]*>(.*?)</style>", raw, re.S | re.I))
    defined = set(re.findall(r"\.([A-Za-z][A-Za-z0-9_-]{2,})", css_text + "\n" + "\n".join(inline)))

    IGNORE_PREFIX = ("is-", "has-", "js-", "no-")
    used: dict[str, list[str]] = {}
    for page in sorted(root.glob("*.html")):
        raw = page.read_text(encoding="utf-8", errors="replace")
        for attr in re.findall(r'class="([^"]+)"', raw):
            for cls in attr.split():
                if len(cls) < 3 or cls.startswith(IGNORE_PREFIX):
                    continue
                used.setdefault(cls, []).append(page.name)

    orphan = {c: v for c, v in used.items() if c not in defined}

    # 真孤儿 vs 历史遗留：只有「曾经有规则、现在没了」才是事故。
    # 大量孤儿是历史遗留——比如 .specimen-body 从来就没写过规则，
    # 它是个裸 div，display:block 本来就够用，删不删都一样。
    # 所以用一份基线存档区分：基线内的静默（它一直如此），
    # 基线外新增的才升级为 FAIL ——「新加了一个用了却没定义样式的类」
    # 或「删掉了一个别人还在用的类的规则」都会命中这一条。
    baseline_file = root / ".orphan-baseline"
    known = set()
    if baseline_file.exists():
        known = {ln.strip() for ln in baseline_file.read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.startswith("#")}

    fresh = {c: v for c, v in orphan.items() if c not in known}
    legacy = {c: v for c, v in orphan.items() if c in known}

    # 基线内的历史遗留不单独报 WARN：它们已确认无样式也不影响布局（多是不需要
    # 样式的裸 div）。报了只会让「零 FAIL 零 WARN」的门禁无法通过，而它并不指任何问题。
    # 需要看清单时用 --list-orphans。
    # 没有基线文件时降级为 WARN：新手册第一次跑不该被一堆历史遗留挡在门外，
    # 但也不该静默——WARN 会出现在报告里，看到后跑 --write-orphan-baseline 定基线。
    # 有基线之后，基线外新增的才是 FAIL（那时「新加一个没样式的类」就是真问题）。
    level = "FAIL" if baseline_file.exists() else "WARN"
    for cls, files in sorted(fresh.items()):
        findings.append({
            "level": level,
            "page": str(root.name),
            "check": "orphan-class",
            "msg": f'.{cls} 在 {len(files)} 个页面里被使用，但没有任何样式规则'
                   f'（{sorted(set(files))[0]} 等）。要么补样式，要么确认它是有意的裸元素——'
                   f'确认无误后跑 check_structure.py <dir> --write-orphan-baseline 存档',
        })
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description="ACGN 手册静态结构检查")
    ap.add_argument("dir", help="手册目录")
    ap.add_argument("--json", help="把结果写成 JSON")
    ap.add_argument("--write-orphan-baseline", action="store_true",
                    help="把当前孤儿类存档为基线（确认它们无样式也不影响布局时用）")
    ap.add_argument("--write-layout-vitals", action="store_true",
                    help="把当前布局体征（关键容器的 display/列数/宽度）存档")
    ap.add_argument("--list-orphans", action="store_true",
                    help="只列出孤儿类（含已存档的历史遗留），方便核对")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2

    pages = sorted(root.glob("*.html"))
    if not pages:
        print(f"[错误] {root} 下没有 .html 页面", file=sys.stderr)
        return 2

    if args.write_layout_vitals:
        import json as _json
        v = collect_layout_vitals(root)
        if not v:
            print("[错误] 量不到布局体征：需要 node + playwright（及可用 Chromium）", file=sys.stderr)
            return 2
        (root / ".layout-vitals.json").write_text(_json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"布局体征已写入 doc/{root.name}/.layout-vitals.json（{sum(len(x) for x in v.values())} 个选择器）")
        return 0

    if args.write_orphan_baseline:
        css_files_ = sorted((root / "_shared").glob("*.css")) if (root / "_shared").is_dir() else []
        css_all = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in css_files_)
        inline_all = []
        for page in pages:
            inline_all.extend(re.findall(r"<style[^>]*>(.*?)</style>",
                                         page.read_text(encoding="utf-8", errors="replace"), re.S | re.I))
        defined_all = set(re.findall(r"\.([A-Za-z][A-Za-z0-9_-]{2,})", css_all + "\n" + "\n".join(inline_all)))
        used_all: dict[str, list[str]] = {}
        for page in pages:
            for attr in re.findall(r'class="([^"]+)"', page.read_text(encoding="utf-8", errors="replace")):
                for cls in attr.split():
                    if len(cls) >= 3 and not cls.startswith(("is-", "has-", "js-", "no-")):
                        used_all.setdefault(cls, []).append(page.name)
        orphans = sorted(c for c in used_all if c not in defined_all)
        bl = root / ".orphan-baseline"
        bl.write_text(
            "# 孤儿类基线：这些 class 在 HTML 里被使用，但样式表（含内联 <style>）里没有规则。\n"
            "# 存档意味着「已确认它们无样式也不影响布局」（多是裸 div，浏览器默认值够用）。\n"
            "# 本文件由 check_structure.py --write-orphan-baseline 生成，新增孤儿会 FAIL。\n"
            + "\n".join(orphans) + "\n", encoding="utf-8")
        print(f"孤儿类基线已写入 {bl}（{len(orphans)} 个）")
        return 0

    all_findings: list[dict] = []
    all_ids: dict[str, list[str]] = {}
    raws: dict[str, str] = {}
    unit_count = 0
    unit_re = re.compile(r'\bid="([a-z]{1,2}-\d{3})"')

    for p in pages:
        rel = p.name
        raws[rel] = p.read_text(encoding="utf-8", errors="replace")
        findings, parser = check_page(p, rel)
        all_findings.extend(findings)
        for i in parser.ids:
            all_ids.setdefault(i, []).append(rel)
        unit_count += len(unit_re.findall(raws[rel]))

    # 跨页知识单元编号唯一性
    for uid, where in all_ids.items():
        if unit_re.fullmatch(f'id="{uid}"') or re.fullmatch(r"[a-z]{1,2}-\d{3}", uid):
            if len(where) > 1:
                all_findings.append(
                    {
                        "level": "FAIL",
                        "page": ", ".join(where),
                        "check": "unit-id-unique",
                        "msg": f"知识单元编号 {uid} 在多页重复出现",
                    }
                )

    # 编号可见性：锚点存在还不够，引用处要能看见 M-014 这类字样，
    # 否则读者按编号找内容时会「链接对得上、眼睛找不到」。
    unit_ids = {i for i in all_ids if re.fullmatch(r"[a-z]{1,2}-\d{3}", i)}
    if unit_ids:
        readable = "\n".join(visible_text(r) for r in raws.values())
        visible_numbers = {m.group(0).upper() for m in re.finditer(r"\b[A-Za-z]{1,2}-\d{3}\b", readable)}
        invisible = sorted(u.upper() for u in unit_ids if u.upper() not in visible_numbers)
        if invisible:
            all_findings.append(
                {
                    "level": "WARN",
                    "page": "-",
                    "check": "unit-number-visible",
                    "msg": f"{len(invisible)} 个单元编号只存在于 id 属性、正文/索引里看不到：{', '.join(invisible[:12])}"
                    + ("…" if len(invisible) > 12 else ""),
                }
            )

    css_files = sorted(root.glob("_shared/*.css")) + sorted(root.glob("*.css"))
    js_files = sorted(root.glob("_shared/*.js")) + sorted(root.glob("*.js"))
    if not css_files:
        all_findings.append(
            {"level": "FAIL", "page": "-", "check": "shared-css", "msg": "未找到 _shared/style.css"}
        )
    else:
        all_findings.extend(check_css(css_files, root))
        all_findings.extend(check_orphan_classes(root, css_files))
        all_findings.extend(check_layout_vitals(root, root / '.layout-vitals.json'))
        # 常驻顶栏 ↔ 滚动偏移：样式来自 CSS 文件与页内 <style>，脚本只看有没有自己调滚动
        sheet = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in css_files)
        inline = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", "\n".join(raws.values()), re.S | re.I))
        js_text = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in js_files)
        js_text += "\n" + "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", "\n".join(raws.values()), re.S | re.I))
        all_findings.extend(check_scroll_offset(strip_comments(sheet) + "\n" + strip_comments(inline), js_text))

    all_findings.extend(check_cache_fingerprint(root, pages, raws))
    all_findings.extend(check_cdn_in_shared(css_files, js_files, root))

    if not (root / "_shared" / "script.js").exists():
        all_findings.append(
            {"level": "WARN", "page": "-", "check": "shared-js", "msg": "未找到 _shared/script.js"}
        )
    if not (root / "index.html").exists():
        all_findings.append({"level": "FAIL", "page": "-", "check": "entry", "msg": "缺少 index.html 入口"})

    fails = [f for f in all_findings if f["level"] == "FAIL"]
    warns = [f for f in all_findings if f["level"] == "WARN"]

    print("=" * 68)
    print(f"结构检查  {root}")
    print(f"  页面 {len(pages)} · 知识单元 {unit_count} · 唯一 id {len(all_ids)}")
    print("=" * 68)
    for f in all_findings:
        mark = "✗" if f["level"] == "FAIL" else "!"
        print(f"  {mark} [{f['check']}] {f['page']}: {f['msg']}")
    if not all_findings:
        print("  ✓ 全部通过")
    print("-" * 68)
    print(f"结果：FAIL {len(fails)} · WARN {len(warns)}")

    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "dir": str(root),
                    "pages": len(pages),
                    "units": unit_count,
                    "fail": len(fails),
                    "warn": len(warns),
                    "findings": all_findings,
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
