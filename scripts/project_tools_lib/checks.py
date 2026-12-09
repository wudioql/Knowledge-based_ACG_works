from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from .common import (
    DEFAULT_MEDIUM_ID,
    DOC_LINK_FILES,
    DOCS_ROOT,
    HTML_ATTR_RE,
    HTML_LINK_ROOTS,
    HTMLValidator,
    IGNORE_PREFIXES,
    MD_LINK_RE,
    METRICS_PATH,
    ROOT,
    load_json,
    print_items,
)
from .homepage import build_html, build_label_maps, build_runtime_data

# 描述字段字数与句式软区间（对齐既有卡片视觉密度，越界仅提示 WARN，不阻断构建）
ENTRY_BANDS = {
    "subtitle": {"min": 6, "max": 13, "period": False},
    "tags": {"min": 4, "max": 6, "item_min": 2, "item_max": 9, "total_min": 12, "total_max": 30},
    "summary": {"min": 25, "max": 34, "period": True},
    "scale": {"min": 7, "max": 45, "period": False, "digit": True},
    "structure": {"min": 27, "max": 35, "period": True, "needs": "适合"},
    "startHere": {"min": 18, "max": 32, "period": True, "needs": "先"},
}
METHOD_TAG_RE = re.compile(
    r"(笔记法|笔记体|学习法|记忆法|读书法|阅读法|拆解法|输出法|对照法|卡片盒|主题阅读|三项对照|三栏对照|索引法|方法论)"
)


def _check_entry_copy(folder: str, item: dict) -> tuple[list[str], list[str]]:
    """检查单条注册记录的描述字段类型（错误）与排版一致性（警告）。"""
    errs: list[str] = []
    warns: list[str] = []
    for name, band in ENTRY_BANDS.items():
        val = item.get(name)
        if val in (None, "", []):
            continue
        if name == "tags":
            if not isinstance(val, list) or not all(isinstance(t, str) for t in val):
                errs.append(f"手册 {folder} 的 `tags` 必须是字符串数组。")
                continue
            if not (band["min"] <= len(val) <= band["max"]):
                warns.append(f"手册 {folder} `tags` 数量 {len(val)}（推荐 {band['min']}–{band['max']} 个）")
            for t in val:
                if METHOD_TAG_RE.search(t):
                    warns.append(f"手册 {folder} 标签「{t}」偏向阅读方法名而非知识域")
            total_len = sum(len(t) for t in val)
            if not (band["total_min"] <= total_len <= band["total_max"]):
                warns.append(f"手册 {folder} `tags` 总字数 {total_len}（推荐 {band['total_min']}–{band['total_max']} 字）")
            continue

        if not isinstance(val, str):
            errs.append(f"手册 {folder} 的 `{name}` 必须是字符串。")
            continue
        n = len(val)
        if n < band["min"] or n > band["max"]:
            warns.append(f"手册 {folder} `{name}` 长度 {n} 字（推荐 {band['min']}–{band['max']} 字）")
        if band.get("period") is True and not val.endswith("。"):
            warns.append(f"手册 {folder} `{name}` 建议以句号「。」收尾")
        if band.get("period") is False and val.endswith("。"):
            warns.append(f"手册 {folder} `{name}` 为短语，建议不带句号")
        if band.get("digit") and not re.search(r"\d", val):
            warns.append(f"手册 {folder} `{name}` 建议包含卷/篇计数数字")
        if band.get("needs") and band["needs"] not in val:
            warns.append(f"手册 {folder} `{name}` 建议包含「{band['needs']}」引导语")
        if name == "startHere" and ("://" in val or ".html" in val):
            warns.append(f"手册 {folder} `startHere` 应为阅读路径散文而非 URL/文件名")
    return errs, warns


def normalize_target(raw: str) -> str | None:
    value = raw.strip()
    if not value or value.startswith(IGNORE_PREFIXES):
        return None
    value = value.split("#", 1)[0].split("?", 1)[0].strip()
    if not value or value.startswith(IGNORE_PREFIXES):
        return None
    return value


def extract_md_links(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [m.group(1) for m in MD_LINK_RE.finditer(path.read_text(encoding="utf-8"))]


def extract_html_links(path: Path) -> list[str]:
    return [m.group(1) for m in HTML_ATTR_RE.finditer(path.read_text(encoding="utf-8"))]


def iter_html_files() -> Iterable[Path]:
    for root in HTML_LINK_ROOTS:
        if root.is_file():
            yield root
        elif root.is_dir():
            yield from sorted(root.rglob("*.html"))


def resolve_target(base: Path, raw: str) -> Path:
    return (base.parent / raw).resolve()


def validate_paths(paths: Iterable[Path], extractor, label: str) -> tuple[list[str], list[str]]:
    checked: list[str] = []
    missing: list[str] = []
    for path in paths:
        for raw_link in extractor(path):
            link = normalize_target(raw_link)
            if not link:
                continue
            target = resolve_target(path, link)
            checked.append(f"{path.relative_to(ROOT)} -> {link}")
            if not target.exists():
                missing.append(f"{label}: {path.relative_to(ROOT)} -> {link}")
    return checked, missing


def _validate_against_schema(registry: list[object], schema_path: Path) -> list[str]:
    """使用标准库按 `_data/handbooks.schema.json` 校验注册表字段契约。"""
    if not schema_path.is_file():
        return [f"缺少注册表 Schema 文件：{schema_path.relative_to(ROOT)}"]
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    item_schema = schema.get("items", {})
    required = item_schema.get("required", [])
    props = item_schema.get("properties", {})
    allow_extra = item_schema.get("additionalProperties", True)
    errs: list[str] = []

    for idx, entry in enumerate(registry, 1):
        if not isinstance(entry, dict):
            errs.append(f"Schema: 第 {idx} 项必须是对象")
            continue
        label = entry.get("folder") or f"#{idx}"
        for req in required:
            if req not in entry:
                errs.append(f"Schema [{label}]: 缺少必填字段 `{req}`")
        if not allow_extra:
            extras = sorted(set(entry.keys()) - set(props.keys()))
            if extras:
                errs.append(f"Schema [{label}]: 存在未声明字段 {', '.join(extras)}")
        for key, val in entry.items():
            spec = props.get(key)
            if not spec:
                continue
            expected_type = spec.get("type")
            if expected_type == "string":
                if not isinstance(val, str):
                    errs.append(f"Schema [{label}]: `{key}` 必须是字符串")
                    continue
                if "minLength" in spec and len(val) < spec["minLength"]:
                    errs.append(f"Schema [{label}]: `{key}` 长度不能小于 {spec['minLength']}")
                if "pattern" in spec and not re.fullmatch(spec["pattern"], val):
                    errs.append(f"Schema [{label}]: `{key}`={val!r} 不符合格式 {spec['pattern']}")
            elif expected_type == "array":
                if not isinstance(val, list):
                    errs.append(f"Schema [{label}]: `{key}` 必须是数组")
                    continue
                if "minItems" in spec and len(val) < spec["minItems"]:
                    errs.append(f"Schema [{label}]: `{key}` 至少需要 {spec['minItems']} 项")
                if "maxItems" in spec and len(val) > spec["maxItems"]:
                    errs.append(f"Schema [{label}]: `{key}` 最多不超过 {spec['maxItems']} 项")
                if spec.get("uniqueItems") and len(set(map(str, val))) != len(val):
                    errs.append(f"Schema [{label}]: `{key}` 包含重复项")
                sub = spec.get("items", {})
                for item_v in val:
                    if sub.get("type") == "string" and not isinstance(item_v, str):
                        errs.append(f"Schema [{label}]: `{key}` 元素必须是字符串")
                        continue
                    if isinstance(item_v, str):
                        if "enum" in sub and item_v not in sub["enum"]:
                            errs.append(f"Schema [{label}]: `{key}` 值 {item_v!r} 不在允许枚举 {sub['enum']} 内")
                        if "minLength" in sub and len(item_v) < sub["minLength"]:
                            errs.append(f"Schema [{label}]: `{key}` 元素 {item_v!r} 短于 {sub['minLength']} 字")
                        if "maxLength" in sub and len(item_v) > sub["maxLength"]:
                            errs.append(f"Schema [{label}]: `{key}` 元素 {item_v!r} 长于 {sub['maxLength']} 字")
    return errs


def cmd_validate(*, check_copy: bool = True) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []

    try:
        homepage_data = load_json(ROOT / "_data" / "homepage-data.json")
        registry = load_json(ROOT / "_data" / "handbooks.json")
    except Exception as exc:
        print(f"[FATAL] 无法读取数据源：{exc}")
        return 1

    if not isinstance(registry, list):
        print("[FATAL] _data/handbooks.json 必须是数组。")
        return 1

    errors.extend(_validate_against_schema(registry, ROOT / "_data" / "handbooks.schema.json"))

    domain_labels, medium_labels, _ = build_label_maps(homepage_data)
    medium_ids = {key for key in medium_labels if key != DEFAULT_MEDIUM_ID}
    seen_folders: set[str] = set()
    seen_titles: set[str] = set()

    for index, item in enumerate(registry, start=1):
        if not isinstance(item, dict):
            errors.append(f"第 {index} 条手册记录不是对象。")
            continue

        folder = str(item.get("folder", "")).strip()
        title = str(item.get("title", "")).strip()
        if not folder:
            errors.append(f"第 {index} 条手册记录缺少 folder。")
            continue
        if not title:
            errors.append(f"手册 {folder} 缺少 title。")
        if folder in seen_folders:
            errors.append(f"folder 重复：{folder}")
        seen_folders.add(folder)
        if title in seen_titles:
            warnings.append(f"title 重复：{title}")
        seen_titles.add(title)

        folder_path = DOCS_ROOT / folder
        if not folder_path.is_dir():
            errors.append(f"手册目录不存在：doc/{folder}")
            continue
        if not (folder_path / "index.html").is_file():
            errors.append(f"缺少手册首页：doc/{folder}/index.html")

        page_count = len(list(folder_path.glob("*.html")))
        infos.append(f"{folder}: {page_count} 页")

        raw_domains = item.get("domains", item.get("domain"))
        domains = [raw_domains] if isinstance(raw_domains, str) else list(raw_domains or [])
        if not domains:
            warnings.append(f"手册 {folder} 未填 domains（将回落到待归类）")
        else:
            unknown = [str(v) for v in domains if str(v).strip() not in domain_labels]
            if unknown:
                warnings.append(f"手册 {folder} 使用了未定义 domain：{', '.join(unknown)}")

        raw_medium = item.get("medium")
        mediums = [raw_medium] if isinstance(raw_medium, str) else list(raw_medium or [])
        if not mediums:
            warnings.append(f"手册 {folder} 未填 medium（将回落到其他）")
        else:
            unknown = [str(v) for v in mediums if str(v).strip() not in medium_ids]
            if unknown:
                warnings.append(f"手册 {folder} 使用了未定义 medium：{', '.join(unknown)}")

        custom_href = str(item.get("href", "")).strip()
        if custom_href and not resolve_target(ROOT / "index.html", custom_href).exists():
            errors.append(f"手册 {folder} 的自定义 href 不存在：{custom_href}")

        if check_copy:
            c_errs, c_warns = _check_entry_copy(folder, item)
            errors.extend(c_errs)
            warnings.extend(c_warns)

    doc_dirs = sorted(p.name for p in DOCS_ROOT.iterdir() if p.is_dir()) if DOCS_ROOT.exists() else []
    unregistered = [name for name in doc_dirs if name not in seen_folders]
    if unregistered:
        warnings.append("doc/ 下未登记目录：" + ", ".join(unregistered))

    try:
        data, works, filters, domains, metrics = build_runtime_data()
        rendered_html = build_html(data, works, domains, filters, metrics)
        HTMLValidator().feed(rendered_html)
    except Exception as exc:
        errors.append(f"首页生成校验失败：{exc}")

    print(f"Registry validation: {len(registry)} registered / {len(doc_dirs)} folders ({', '.join(infos)})")
    print_items("Warnings", warnings)
    print_items("Errors", errors)
    return 1 if errors else 0


def cmd_check_links() -> int:
    md_checked, md_missing = validate_paths(DOC_LINK_FILES, extract_md_links, "Markdown")
    html_files = list(iter_html_files())
    html_checked, html_missing = validate_paths(html_files, extract_html_links, "HTML")
    missing = md_missing + html_missing

    print(f"Link check: {len(DOC_LINK_FILES) + len(html_files)} files, {len(md_checked) + len(html_checked)} links checked.")
    print_items("Broken links", missing)
    return 1 if missing else 0


def print_metrics_summary() -> None:
    if not METRICS_PATH.exists():
        return
    m = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    print(f"Metrics: {m.get('totalHandbooks', 0)} handbooks / {m.get('totalPages', 0)} pages / {m.get('totalDomains', 0)} domains")
