from __future__ import annotations

import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "_data" / "homepage-data.json"
HANDBOOKS_PATH = ROOT / "_data" / "handbooks.json"
METRICS_PATH = ROOT / "_data" / "project-metrics.json"
CDN_POLICY_PATH = ROOT / "_data" / "cdn-policy.json"
DOCS_ROOT = ROOT / "doc"
OUTPUT_PATH = ROOT / "index.html"
HOME_BUTTON_CSS = ROOT / "_shared" / "home-button.css"
HOME_BUTTON_JS = ROOT / "_shared" / "home-button.js"

DOC_LINK_FILES = [
    ROOT / "README.md",
    ROOT / "ARCHITECTURE.md",
    ROOT / "CONTRIBUTING.md",
]
HTML_LINK_ROOTS = [ROOT / "index.html", ROOT / "doc"]

DEFAULT_DOMAIN_ID = "uncategorized"
DEFAULT_DOMAIN_LABEL = "待归类"
DEFAULT_MEDIUM_ID = "other"
DEFAULT_MEDIUM_LABEL = "其他"

CONTENT_PREFIXES = (
    "vol-",
    "arc-",
    "ch-",
    "ep-",
    "part-",
    "section-",
    "lesson-",
    "unit-",
    "chapter-",
)
SUPPORT_PREFIXES = (
    "glossary",
    "references",
    "characters",
    "guidebooks",
    "specials",
    "spin-offs",
    "appendix",
    "appendices",
    "timeline",
    "timelines",
    "map",
    "maps",
    "guide",
    "guides",
    "notes",
    "note",
    "resources",
    "resource",
    "about",
    "faq",
)

IGNORE_PREFIXES = (
    "http://",
    "https://",
    "mailto:",
    "tel:",
    "javascript:",
    "data:",
    "#",
)

MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
HTML_ATTR_RE = re.compile(r'(?:href|src)="([^"]+)"')
CSS_TAG_RE = re.compile(r'<link[^>]+href="[^"]*_shared/home-button\.css"[^>]*>')
JS_TAG_RE = re.compile(r'<script[^>]+src="[^"]*_shared/home-button\.js"[^>]*></script>')


class HTMLValidator(HTMLParser):
    def error(self, message: str) -> None:  # pragma: no cover
        raise Exception(message)


def e(text: object) -> str:
    return escape(str(text), quote=True)


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_if_changed(path: Path, text: str, *, encoding: str = "utf-8") -> bool:
    """内容没变就不写盘，返回「是否真的写了」。

    为什么必须这样：`inject-home-buttons` 每次都会走一遍全部 137 页，
    即便内容逐字节相同也会 `write_text`。结果是内容幂等、mtime 全变——
    git 看起来永远是脏的、编辑器与同步工具被无谓触发，更要紧的是
    **「文件有没有被改动」这个信号被用坏了**：它本来可以直接回答
    「这一轮到底做了什么」，现在回答不了。重复运行必须做到零写入。
    """
    try:
        if path.exists() and path.read_text(encoding=encoding) == text:
            return False
    except (OSError, UnicodeDecodeError):
        pass
    path.write_text(text, encoding=encoding)
    return True


def save_json(path: Path, payload: object) -> bool:
    return write_if_changed(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def render_attrs(attrs: dict[str, object]) -> str:
    parts = []
    for key, value in attrs.items():
        if value is None:
            continue
        if value is True:
            parts.append(key)
        else:
            parts.append(f'{key}="{e(value)}"')
    return " ".join(parts)


def render_links(items: list[dict[str, object]], class_name: str = "") -> str:
    html = []
    for item in items:
        attrs = {"href": item["href"]}
        if item.get("external"):
            attrs["target"] = "_blank"
            attrs["rel"] = "noopener"
        class_attr = f' class="{class_name}"' if class_name else ""
        html.append(f'<a{class_attr} {render_attrs(attrs)}>{e(item["label"])}</a>')
    return "\n".join(html)


def print_items(label: str, items: Iterable[str]) -> None:
    items = list(items)
    if not items:
        return
    print(f"\n{label} ({len(items)}):")
    for item in items:
        print(f"  - {item}")


def ask_yes_no(message: str, default: bool = False) -> bool:
    prompt_tag = "[Y/n]" if default else "[y/N]"
    try:
        raw = input(f"{message} {prompt_tag}: ").strip().lower()
    except EOFError:
        return False
    if raw == "":
        return default
    return raw in {"y", "yes"}


def pause_before_menu(message: str = "按回车继续...") -> None:
    try:
        input(f"\n{message}")
    except EOFError:
        pass
