from __future__ import annotations

import re
from typing import Any

from .common import (
    CSS_TAG_RE,
    DOCS_ROOT,
    HOME_BUTTON_CSS,
    HOME_BUTTON_JS,
    JS_TAG_RE,
    ROOT,
    print_items,
    write_if_changed,
)


def compute_prefix(path):
    rel_parent = path.relative_to(ROOT).parent
    depth = len(rel_parent.parts)
    return "../" * depth


def remove_existing_tag_blocks(text: str, pattern) -> str:
    return pattern.sub("", text)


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


def normalize_tag_block(text: str, pattern, desired_tag: str, closing_tag: str):
    matches = list(pattern.finditer(text))
    expected_block = f"  {desired_tag}\n{closing_tag}"

    if not matches:
        return (
            insert_normalized_tag_block(text, desired_tag, closing_tag, f"缺少 {closing_tag}"),
            "inserted",
        )

    if len(matches) == 1:
        current = matches[0].group(0).strip()
        if current == desired_tag and expected_block in text:
            return text, "ok"
        cleaned_text = remove_existing_tag_blocks(text, pattern)
        return (
            insert_normalized_tag_block(cleaned_text, desired_tag, closing_tag, f"更新后缺少 {closing_tag}"),
            "updated",
        )

    cleaned_text = remove_existing_tag_blocks(text, pattern)
    return (
        insert_normalized_tag_block(cleaned_text, desired_tag, closing_tag, f"去重后缺少 {closing_tag}"),
        "deduped",
    )


def cmd_inject_home_buttons() -> int:
    if not HOME_BUTTON_CSS.exists() or not HOME_BUTTON_JS.exists():
        print("[FATAL] 缺少统一返回首页按钮资源文件。")
        return 1

    html_files = sorted(DOCS_ROOT.rglob("*.html")) if DOCS_ROOT.exists() else []
    if not html_files:
        print("[FATAL] doc/ 下没有可注入的 HTML 页面。")
        return 1

    summary = {
        "files": len(html_files),
        "written": 0,
        "css_inserted": 0,
        "css_updated": 0,
        "css_deduped": 0,
        "css_ok": 0,
        "js_inserted": 0,
        "js_updated": 0,
        "js_deduped": 0,
        "js_ok": 0,
    }
    errors: list[str] = []

    for path in html_files:
        prefix = compute_prefix(path)
        css_tag = f'<link rel="stylesheet" href="{prefix}_shared/home-button.css">'
        js_tag = f'<script src="{prefix}_shared/home-button.js" data-home-href="{prefix}index.html"></script>'

        try:
            text = path.read_text(encoding="utf-8")
            text, css_status = normalize_tag_block(text, CSS_TAG_RE, css_tag, "</head>")
            text, js_status = normalize_tag_block(text, JS_TAG_RE, js_tag, "</body>")
            # 内容不变就不写盘：重复注入必须做到零写入（mtime 也不能变）
            if write_if_changed(path, text):
                summary["written"] += 1
            summary[f"css_{css_status}"] += 1
            summary[f"js_{js_status}"] += 1

            final_text = text
            if css_tag not in final_text:
                errors.append(f"{path.relative_to(ROOT)}: CSS 注入校验失败")
            if js_tag not in final_text:
                errors.append(f"{path.relative_to(ROOT)}: JS 注入校验失败")
        except Exception as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")

    print("Home button injection summary")
    print("=" * 29)
    print(f"处理页面数：{summary['files']}（实际写盘 {summary['written']}）")
    print(
        "CSS -> inserted: {css_inserted}, updated: {css_updated}, deduped: {css_deduped}, ok: {css_ok}".format(
            **summary
        )
    )
    print(
        "JS  -> inserted: {js_inserted}, updated: {js_updated}, deduped: {js_deduped}, ok: {js_ok}".format(
            **summary
        )
    )
    print_items("Injection errors", errors)

    if errors:
        print("\n结果：失败（存在注入错误）")
        return 1

    print("\n结果：通过")
    return 0


def cmd_strip_home_buttons() -> int:
    html_files = sorted(DOCS_ROOT.rglob("*.html")) if DOCS_ROOT.exists() else []
    if not html_files:
        print("[FATAL] doc/ 下没有可处理的 HTML 页面。")
        return 1

    stripped_css = 0
    stripped_js = 0
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        new_text, css_count = CSS_TAG_RE.subn("", text)
        new_text, js_count = JS_TAG_RE.subn("", new_text)
        if css_count or js_count:
            new_text = new_text.replace("\n\n</head>", "\n</head>")
            new_text = new_text.replace("\n\n</body>", "\n</body>")
            write_if_changed(path, new_text)
        stripped_css += css_count
        stripped_js += js_count

    print("Home button strip summary")
    print("=" * 25)
    print(f"处理页面数：{len(html_files)}")
    print(f"移除 CSS 标签：{stripped_css}")
    print(f"移除 JS 标签：{stripped_js}")
    print("\n结果：通过")
    return 0


def inspect_home_buttons() -> dict[str, Any]:
    """扫描 doc/**/*.html 中返回首页按钮标签的状态（纯只读）。"""
    html_files = sorted(DOCS_ROOT.rglob("*.html")) if DOCS_ROOT.exists() else []
    errors: list[str] = []
    summary = {
        "files": len(html_files),
        "ok": 0,
        "uninjected": 0,
        "has_any_tag": 0,
        "missing_css": 0,
        "missing_js": 0,
        "duplicate_css": 0,
        "duplicate_js": 0,
        "mismatch_css": 0,
        "mismatch_js": 0,
    }
    by_folder: dict[str, dict[str, int]] = {}

    for path in html_files:
        rel = path.relative_to(ROOT)
        folder = rel.parts[1] if len(rel.parts) >= 3 else "(root)"
        bucket = by_folder.setdefault(
            folder,
            {
                "files": 0,
                "ok": 0,
                "bad": 0,
                "missing_both": 0,
                "missing_css_other": 0,
                "missing_js_other": 0,
                "duplicate_css": 0,
                "duplicate_js": 0,
                "mismatch_css": 0,
                "mismatch_js": 0,
            },
        )
        bucket["files"] += 1

        prefix = compute_prefix(path)
        expected_css = f'<link rel="stylesheet" href="{prefix}_shared/home-button.css">'
        expected_js = f'<script src="{prefix}_shared/home-button.js" data-home-href="{prefix}index.html"></script>'
        text = path.read_text(encoding="utf-8")
        css_matches = list(CSS_TAG_RE.finditer(text))
        js_matches = list(JS_TAG_RE.finditer(text))
        file_ok = True

        if css_matches or js_matches:
            summary["has_any_tag"] += 1
        else:
            summary["uninjected"] += 1
            bucket["missing_both"] += 1

        if not css_matches:
            summary["missing_css"] += 1
            if js_matches:
                bucket["missing_css_other"] += 1
            errors.append(f"{rel}: 缺少 home-button.css 标签")
            file_ok = False
        elif len(css_matches) > 1:
            summary["duplicate_css"] += 1
            bucket["duplicate_css"] += 1
            errors.append(f"{rel}: home-button.css 标签重复")
            file_ok = False
        elif css_matches[0].group(0).strip() != expected_css:
            summary["mismatch_css"] += 1
            bucket["mismatch_css"] += 1
            errors.append(f"{rel}: home-button.css 标签路径不匹配")
            file_ok = False

        if not js_matches:
            summary["missing_js"] += 1
            if css_matches:
                bucket["missing_js_other"] += 1
            errors.append(f"{rel}: 缺少 home-button.js 标签")
            file_ok = False
        elif len(js_matches) > 1:
            summary["duplicate_js"] += 1
            bucket["duplicate_js"] += 1
            errors.append(f"{rel}: home-button.js 标签重复")
            file_ok = False
        elif js_matches[0].group(0).strip() != expected_js:
            summary["mismatch_js"] += 1
            bucket["mismatch_js"] += 1
            errors.append(f"{rel}: home-button.js 标签或 data-home-href 不匹配")
            file_ok = False

        if file_ok:
            summary["ok"] += 1
            bucket["ok"] += 1
        else:
            bucket["bad"] += 1

    if summary["files"] == 0:
        state = "empty"
    elif summary["ok"] == summary["files"]:
        state = "ok"
    elif summary["uninjected"] == summary["files"]:
        state = "uninjected"
    else:
        state = "partial"

    return {
        "state": state,
        "summary": summary,
        "by_folder": by_folder,
        "errors": errors,
    }


def format_home_button_status(report: dict[str, Any] | None = None) -> str:
    """返回适合菜单顶部展示的单行返回按钮状态摘要。"""
    if report is None:
        report = inspect_home_buttons()
    summary = report["summary"]
    total = summary["files"]
    ok = summary["ok"]
    state = report["state"]
    if state == "empty":
        return "无可检查页面（0）"
    if state == "ok":
        return f"已全部注入（{ok}/{total}）"
    if state == "uninjected":
        return f"未注入（0/{total}）"
    return f"部分注入或异常（正常 {ok}/{total}）"


def _format_folder_issue_lines(by_folder: dict[str, dict[str, int]]) -> list[str]:
    lines: list[str] = []
    for folder, stats in by_folder.items():
        if stats["bad"] == 0:
            continue
        label = "doc/" if folder == "(root)" else f"doc/{folder}/"
        total = stats["files"]
        if stats["missing_both"] == total:
            lines.append(f"{label}: {total}/{total} 页未注入（缺少 CSS & JS）")
            continue
        parts: list[str] = []
        if stats["missing_both"]:
            parts.append(f"未注入 {stats['missing_both']}")
        if stats["missing_css_other"]:
            parts.append(f"缺 CSS {stats['missing_css_other']}")
        if stats["missing_js_other"]:
            parts.append(f"缺 JS {stats['missing_js_other']}")
        if stats["duplicate_css"]:
            parts.append(f"CSS 重复 {stats['duplicate_css']}")
        if stats["duplicate_js"]:
            parts.append(f"JS 重复 {stats['duplicate_js']}")
        if stats["mismatch_css"]:
            parts.append(f"CSS 不匹配 {stats['mismatch_css']}")
        if stats["mismatch_js"]:
            parts.append(f"JS 不匹配 {stats['mismatch_js']}")
        detail = "、".join(parts)
        lines.append(f"{label}: {stats['bad']}/{total} 页异常（{detail}）")
    return lines


def cmd_check_home_buttons(*, verbose: bool = False, detail_limit: int = 12) -> int:
    report = inspect_home_buttons()
    summary = report["summary"]
    errors = report["errors"]
    if summary["files"] == 0:
        print("[FATAL] doc/ 下没有可检查的 HTML 页面。")
        return 1

    print("Home button check summary")
    print("=" * 25)
    print(f"检查页面数：{summary['files']}")
    print(f"完全正常：{summary['ok']}")
    print(f"缺少 CSS：{summary['missing_css']}")
    print(f"缺少 JS：{summary['missing_js']}")
    print(f"重复 CSS：{summary['duplicate_css']}")
    print(f"重复 JS：{summary['duplicate_js']}")
    print(f"CSS 路径不匹配：{summary['mismatch_css']}")
    print(f"JS / data-home-href 不匹配：{summary['mismatch_js']}")

    if errors:
        if verbose or len(errors) <= detail_limit:
            print_items("Home button issues", errors)
        else:
            folder_lines = _format_folder_issue_lines(report["by_folder"])
            print_items(
                f"Home button issues by handbook [共 {len(errors)} 条问题]",
                folder_lines,
            )
            print("\n提示：已按手册目录汇总；如需查看逐页明细，请运行：")
            print("  python scripts/project_tools.py check-home-buttons --verbose")

    if errors:
        if report["state"] == "uninjected":
            print("\n结果：失败（当前为全库未注入状态；源码默认未注入，CI 部署前会自动执行 inject-home-buttons）")
        else:
            print("\n结果：失败（返回首页按钮状态不符合当前标准）")
        return 1

    print("\n结果：通过")
    return 0
