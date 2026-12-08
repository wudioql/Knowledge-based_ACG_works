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
 12. CDN 版本锁定到小版本、单源白名单与单点按需加载、正文无施工 / TODO / 调试内容

用法：
    python3 check_structure.py <handbook-dir> [--json out.json]

退出码：0 全通过 / 1 有 FAIL / 2 参数或目录错误
"""

from __future__ import annotations

import argparse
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


def main() -> int:
    ap = argparse.ArgumentParser(description="ACGN 手册静态结构检查")
    ap.add_argument("dir", help="手册目录")
    ap.add_argument("--json", help="把结果写成 JSON")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2

    pages = sorted(root.glob("*.html"))
    if not pages:
        print(f"[错误] {root} 下没有 .html 页面", file=sys.stderr)
        return 2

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
        # 常驻顶栏 ↔ 滚动偏移：样式来自 CSS 文件与页内 <style>，脚本只看有没有自己调滚动
        sheet = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in css_files)
        inline = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", "\n".join(raws.values()), re.S | re.I))
        js_text = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in js_files)
        js_text += "\n" + "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", "\n".join(raws.values()), re.S | re.I))
        all_findings.extend(check_scroll_offset(strip_comments(sheet) + "\n" + strip_comments(inline), js_text))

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
