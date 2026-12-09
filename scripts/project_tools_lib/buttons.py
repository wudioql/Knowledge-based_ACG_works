from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

from .common import (
    CSS_TAG_RE,
    DOCS_ROOT,
    HOME_BUTTON_CSS,
    HOME_BUTTON_JS,
    JS_TAG_RE,
    OUTPUT_PATH,
    ROOT,
    print_items,
    write_if_changed,
)

FINGERPRINT_RE = re.compile(r'((?:href|src)=")([^"?]+)\?v=([0-9a-fA-F]{6,32})(")')
SITE_OUT_DEFAULT = ROOT / "_site"

HOME_BUTTON_REQUIRED_VARS = (
    "--reserved-size-mobile",
    "--reserved-right-mobile",
    "--reserved-bottom-mobile",
    "--reserved-size",
    "--reserved-right",
    "--reserved-bottom",
    "--reserved-gap-above",
    "--reserved-gap-below",
)


def compute_prefix(path: Path, site_root: Path) -> str:
    rel_parent = path.relative_to(site_root).parent
    return "../" * len(rel_parent.parts)


def insert_normalized_tag_block(text: str, desired_tag: str, closing_tag: str, error_message: str) -> str:
    closing_index = text.find(closing_tag)
    if closing_index == -1:
        raise ValueError(error_message)
    prefix = text[:closing_index]
    if prefix.endswith("\n"):
        prefix = re.sub(r"\n(?:[ \t]*\n)+$", "\n", prefix)
        prefix = re.sub(r"\n[ \t]+$", "\n", prefix)
    else:
        prefix = prefix.rstrip() + "\n"
    return f"{prefix}  {desired_tag}\n{text[closing_index:]}"


def normalize_tag_block(text: str, pattern: re.Pattern, desired_tag: str, closing_tag: str) -> tuple[str, str]:
    matches = list(pattern.finditer(text))
    expected_block = f"  {desired_tag}\n{closing_tag}"
    if not matches:
        return insert_normalized_tag_block(text, desired_tag, closing_tag, f"缺少 {closing_tag}"), "inserted"
    if len(matches) == 1 and matches[0].group(0).strip() == desired_tag and expected_block in text:
        return text, "ok"
    cleaned = pattern.sub("", text)
    return insert_normalized_tag_block(cleaned, desired_tag, closing_tag, f"缺少 {closing_tag}"), "updated"


def sync_cache_fingerprints(*, dry_run: bool = False) -> int:
    """自动同步源码手册 HTML 页面中的 `?v=<md5>` 资源指纹。"""
    if not DOCS_ROOT.exists():
        return 0
    changed_pages = 0
    for html_path in sorted(DOCS_ROOT.rglob("*.html")):
        orig = html_path.read_text(encoding="utf-8")

        def _repl(m: re.Match) -> str:
            pre, target, old_ver, post = m.groups()
            asset = (html_path.parent / target).resolve()
            if not asset.is_file():
                return m.group(0)
            digest = hashlib.md5(asset.read_bytes()).hexdigest()[: len(old_ver)]
            return f"{pre}{target}?v={digest}{post}"

        updated = FINGERPRINT_RE.sub(_repl, orig)
        if updated != orig:
            changed_pages += 1
            if not dry_run:
                write_if_changed(html_path, updated)
    return changed_pages


def check_source_clean_and_contract() -> int:
    """校验两点：
    1) `_shared/home-button.{css,js}` 真源契约完整（`--reserved-*` 可解析且 `#home-button` 存在）；
    2) 源码 `doc/` 保持 100% 独立自包含（不残留 `home-button.{css,js}` 部署期标签）。
    """
    errors: list[str] = []

    if not HOME_BUTTON_CSS.is_file() or not HOME_BUTTON_JS.is_file():
        errors.append("缺少 _shared/home-button.css 或 _shared/home-button.js")
    else:
        css = HOME_BUTTON_CSS.read_text(encoding="utf-8")
        vals = {
            m.group(1): m.group(2).strip()
            for m in re.finditer(r"(--reserved-[\w-]+)\s*:\s*([^;}]+)", css)
        }
        missing = [v for v in HOME_BUTTON_REQUIRED_VARS if v not in vals]
        if missing:
            errors.append(f"_shared/home-button.css 缺少几何变量：{', '.join(missing)}")
        if "#home-button" not in css:
            errors.append("_shared/home-button.css 缺少 #home-button 选择器")
        for k, v in sorted(vals.items()):
            if k.endswith("-scale"):
                if not re.fullmatch(r"[0-9.]+", v):
                    errors.append(f"_shared/home-button.css 变量 {k}={v!r} 不是纯数字倍率")
            elif not re.fullmatch(r"[0-9.]+(px|rem|em)", v):
                errors.append(f"_shared/home-button.css 变量 {k}={v!r} 不是 px/rem/em 长度")

    leaked: list[str] = []
    if DOCS_ROOT.is_dir():
        for html_path in sorted(DOCS_ROOT.rglob("*.html")):
            text = html_path.read_text(encoding="utf-8")
            if CSS_TAG_RE.search(text) or JS_TAG_RE.search(text):
                leaked.append(str(html_path.relative_to(ROOT)))
    if leaked:
        errors.append(
            f"源码 doc/ 中存在 {len(leaked)} 个页面残留部署期返回首页标签（例如 {leaked[0]}）；"
            "源码应保持独立自包含，返回首页按钮仅在 `build` 阶段注入 `_site/`。"
        )

    print(
        f"Home button contract & clean source: "
        f"{'OK' if not errors else 'FAILED'} "
        f"({len(list(DOCS_ROOT.rglob('*.html'))) if DOCS_ROOT.is_dir() else 0} source pages clean)"
    )
    print_items("Errors", errors)
    return 1 if errors else 0


def inject_home_buttons_into_site(site_root: Path) -> tuple[int, list[str]]:
    """向构建产物目录 `<site_root>/doc/**/*.html` 注入统一返回首页按钮。"""
    doc_out = site_root / "doc"
    html_files = sorted(doc_out.rglob("*.html")) if doc_out.is_dir() else []
    injected = 0
    errors: list[str] = []
    for path in html_files:
        prefix = compute_prefix(path, site_root)
        css_tag = f'<link rel="stylesheet" href="{prefix}_shared/home-button.css">'
        js_tag = f'<script src="{prefix}_shared/home-button.js" data-home-href="{prefix}index.html"></script>'
        try:
            text = path.read_text(encoding="utf-8")
            text, _ = normalize_tag_block(text, CSS_TAG_RE, css_tag, "</head>")
            text, _ = normalize_tag_block(text, JS_TAG_RE, js_tag, "</body>")
            path.write_text(text, encoding="utf-8")
            injected += 1
        except Exception as exc:
            errors.append(f"{path.relative_to(site_root)}: {exc}")
    return injected, errors


def verify_built_site_buttons(site_root: Path) -> list[str]:
    """核验 `_site/doc/**/*.html` 100% 含有准确的返回首页按钮标签与存在目标资源。"""
    doc_out = site_root / "doc"
    html_files = sorted(doc_out.rglob("*.html")) if doc_out.is_dir() else []
    errors: list[str] = []
    if not html_files:
        return ["构建产物 _site/doc/ 下没有 HTML 页面"]
    for path in html_files:
        prefix = compute_prefix(path, site_root)
        expected_css = f'<link rel="stylesheet" href="{prefix}_shared/home-button.css">'
        expected_js = f'<script src="{prefix}_shared/home-button.js" data-home-href="{prefix}index.html"></script>'
        text = path.read_text(encoding="utf-8")
        css_m = list(CSS_TAG_RE.finditer(text))
        js_m = list(JS_TAG_RE.finditer(text))
        if len(css_m) != 1 or css_m[0].group(0).strip() != expected_css:
            errors.append(f"{path.relative_to(site_root)}: home-button.css 标签缺失或路径不匹配")
        if len(js_m) != 1 or js_m[0].group(0).strip() != expected_js:
            errors.append(f"{path.relative_to(site_root)}: home-button.js 标签缺失或路径不匹配")
    return errors


def _ignore_dotfiles(_dir: str, names: list[str]) -> set[str]:
    """构建发布目录时过滤隐藏基线文件（如 `.layout-vitals.json`、`.orphan-baseline`）与审计产物。"""
    return {n for n in names if n.startswith(".") or n == "__pycache__"}


def cmd_build_site(out_dir: Path | None = None) -> int:
    """将整站干净组装到 `_site/`（仅含发布所需文件，自动注入返回首页按钮并校验）。"""
    target = (out_dir or SITE_OUT_DEFAULT).resolve()
    if target == ROOT or ROOT in target.parents and target == DOCS_ROOT:
        print(f"[FATAL] 非法构建输出目录：{target}")
        return 1

    if not OUTPUT_PATH.is_file():
        print("[FATAL] 缺少根 index.html，请先运行 generate 或 sync。")
        return 1

    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    # 1. 写入 .nojekyll（防止 GitHub Pages 的 Jekyll 吞掉 `_shared/` 与 `_data/`）
    (target / ".nojekyll").write_text("", encoding="utf-8")

    # 2. 拷贝根首页与前端共享资源
    shutil.copy2(OUTPUT_PATH, target / "index.html")
    shutil.copytree(ROOT / "_shared", target / "_shared", ignore=_ignore_dotfiles)

    # 3. 拷贝各手册公开静态资产（过滤 .layout-vitals.json / .orphan-baseline 等内部工程基线）
    shutil.copytree(DOCS_ROOT, target / "doc", ignore=_ignore_dotfiles)

    # 4. 仅在构建产物 _site/doc/ 中注入统一返回首页按钮（源码零污染）
    injected, inj_errors = inject_home_buttons_into_site(target)
    verify_errors = verify_built_site_buttons(target)
    all_errors = inj_errors + verify_errors

    rel_out = target.relative_to(ROOT) if target.is_relative_to(ROOT) else target
    print(f"Built site -> {rel_out}/ ({injected} handbook pages injected with #home-button, .nojekyll written)")
    if all_errors:
        print_items("Build errors", all_errors)
        return 1
    return 0
