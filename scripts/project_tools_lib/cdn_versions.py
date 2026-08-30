"""CDN 版本管理：查询最新版本、扫描仓库引用、一键替换。

支持库：ECharts、Mermaid、SVG.js (@svgdotjs/svg.js)
数据源：npm registry (https://registry.npmjs.org/)，仅使用 Python 标准库。
"""

from __future__ import annotations

import json
import re
import urllib.request
import urllib.error
from pathlib import Path

from .common import ROOT

# ---------------------------------------------------------------------------
# 库定义
# ---------------------------------------------------------------------------

LIB_DEFINITIONS: list[dict] = [
    {
        "name": "ECharts",
        "npm_package": "echarts",
        "patterns": [
            re.compile(
                r"https://cdn\.jsdelivr\.net/npm/echarts(?:@[^/]+)?/dist/echarts\.min\.js"
            ),
        ],
        "build_url": lambda version: (
            f"https://cdn.jsdelivr.net/npm/echarts@{version}/dist/echarts.min.js"
        ),
    },
    {
        "name": "Mermaid",
        "npm_package": "mermaid",
        "patterns": [
            re.compile(
                r"https://cdn\.jsdelivr\.net/npm/mermaid(?:@[^/]+)?/dist/mermaid\.esm\.min\.mjs"
            ),
        ],
        "build_url": lambda version: (
            f"https://cdn.jsdelivr.net/npm/mermaid@{version}/dist/mermaid.esm.min.mjs"
        ),
    },
    {
        "name": "SVG.js",
        "npm_package": "@svgdotjs/svg.js",
        "patterns": [
            re.compile(
                r"https://cdn\.jsdelivr\.net/npm/@svgdotjs/svg\.js(?:@[^/]+)?/dist/svg\.min\.js"
            ),
        ],
        "build_url": lambda version: (
            f"https://cdn.jsdelivr.net/npm/@svgdotjs/svg.js@{version}/dist/svg.min.js"
        ),
    },
]

# ---------------------------------------------------------------------------
# npm registry 查询
# ---------------------------------------------------------------------------

_NPM_REGISTRY = "https://registry.npmjs.org/"


def _fetch_npm_latest(package: str) -> str | None:
    """从 npm registry 获取指定包的最新稳定版本号。"""
    url = f"{_NPM_REGISTRY}{package}/latest"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return str(data.get("version"))
    except (urllib.error.URLError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"  [WARN] 查询 {package} 失败：{exc}")
        return None


# ---------------------------------------------------------------------------
# 仓库扫描
# ---------------------------------------------------------------------------

def scan_cdn_references(root: Path) -> list[dict]:
    """扫描仓库中所有 HTML 和 JS 文件，返回 CDN 引用记录。

    扫描范围包括：
    - doc/**/*.html — 当前 CDN 引用的主要载体（<script src> 和 ES Module import）
    - doc/**/*.js — 支持在 _shared/script.js 等文件中通过动态 import 引入外部库

    每条记录格式：
    {
        "lib": "ECharts",
        "file": "doc/maoyuu/vol-01-xxx.html",
        "line": 42,
        "match": "https://cdn.jsdelivr.net/npm/echarts@5/...",
        "version": "5",          # 从 URL 中提取的版本（可能为空）
    }
    """
    results: list[dict] = []
    target_files = sorted(
        {p for ext in ("*.html", "*.js") for p in root.rglob(ext)}
    )
    for lib_def in LIB_DEFINITIONS:
        for target_file in target_files:
            text = target_file.read_text(encoding="utf-8")
            for pattern in lib_def["patterns"]:
                for m in pattern.finditer(text):
                    url = m.group(0)
                    version = _extract_version_from_url(url, lib_def["npm_package"])
                    line_num = text[: m.start()].count("\n") + 1
                    results.append(
                        {
                            "lib": lib_def["name"],
                            "file": str(target_file.relative_to(root)),
                            "line": line_num,
                            "match": url,
                            "version": version,
                        }
                    )
    return results


def _extract_version_from_url(url: str, package: str) -> str:
    """从 CDN URL 中提取版本号（@ 之后到第一个 / 之前的部分）。

    如果 URL 不含 @（如 echarts/dist/...），返回 "unpinned"。
    """
    pkg_segment = package.split("/")[-1]  # @svgdotjs/svg.js -> svg.js
    # 找到包名在 URL 中的位置
    idx = url.find(pkg_segment)
    if idx == -1:
        return "unknown"
    rest = url[idx + len(pkg_segment) :]
    if rest.startswith("@"):
        version = rest[1:].split("/", 1)[0]
        return version if version else "unpinned"
    return "unpinned"


# ---------------------------------------------------------------------------
# 替换
# ---------------------------------------------------------------------------

def replace_cdn_references(
    root: Path,
    target_versions: dict[str, str] | None = None,
    dry_run: bool = False,
) -> int:
    """将仓库中所有匹配的 CDN 引用替换为指定版本。

    Args:
        root: 仓库根目录。
        target_versions: {库名: 目标版本}，如 {"ECharts": "6.1.0"}。
            如果为 None，则自动查询最新版本。
        dry_run: 仅输出变更预览，不实际写入文件。

    Returns:
        0 表示成功，1 表示出错。
    """
    # 1. 查询目标版本
    lib_map = {lib["name"]: lib for lib in LIB_DEFINITIONS}
    resolved_versions: dict[str, str] = {}
    missing_libs: list[str] = []

    for lib_def in LIB_DEFINITIONS:
        name = lib_def["name"]
        if target_versions and name in target_versions:
            resolved_versions[name] = target_versions[name]
        else:
            print(f"查询 {name} ({lib_def['npm_package']}) 最新版本...")
            latest = _fetch_npm_latest(lib_def["npm_package"])
            if latest:
                resolved_versions[name] = latest
            else:
                missing_libs.append(name)

    if missing_libs:
        print(f"[ERROR] 无法获取以下库的最新版本：{', '.join(missing_libs)}")
        return 1

    # 2. 扫描现有引用
    refs = scan_cdn_references(root)
    if not refs:
        print("未找到任何 CDN 引用记录。")
        return 0

    # 3. 构建替换映射
    files_to_update: dict[Path, list[tuple[str, str]]] = {}  # file -> [(old, new)]
    stats = {
        "scanned_files": set(),
        "total_refs": len(refs),
        "replaced": 0,
        "skipped": 0,
        "unchanged": 0,
    }

    for ref in refs:
        file_path = root / ref["file"]
        lib_name = ref["lib"]
        lib_def = lib_map.get(lib_name)
        if not lib_def:
            stats["skipped"] += 1
            continue

        new_url = lib_def["build_url"](resolved_versions[lib_name])

        if ref["match"] == new_url:
            stats["unchanged"] += 1
            continue

        if file_path not in files_to_update:
            files_to_update[file_path] = []
        files_to_update[file_path].append((ref["match"], new_url))
        stats["scanned_files"].add(ref["file"])
        stats["replaced"] += 1

    # 4. 输出摘要
    print("\nCDN version replacement summary")
    print("=" * 34)
    print(f"引用总数：{stats['total_refs']}")
    print(f"需替换：{stats['replaced']}")
    print(f"已最新（无变化）：{stats['unchanged']}")
    print(f"跳过：{stats['skipped']}")
    print(f"涉及文件数：{len(stats['scanned_files'])}")

    for lib_name, version in resolved_versions.items():
        print(f"  {lib_name} -> {version}")

    if stats["replaced"] == 0:
        print("\n所有引用已是目标版本，无需变更。")
        return 0

    if dry_run:
        # 建立 match -> lib_def 的反向索引，确保每个替换项对应正确的库
        ref_lib_map: dict[str, dict] = {}
        for ref in refs:
            lib_def = lib_map.get(ref["lib"])
            if lib_def:
                ref_lib_map[ref["match"]] = lib_def
        print("\n[DRY RUN] 以下变更将被执行：")
        for file_path, replacements in files_to_update.items():
            rel = file_path.relative_to(root)
            print(f"\n  {rel}:")
            for old, new in replacements:
                current_lib = ref_lib_map.get(old)
                pkg = current_lib["npm_package"] if current_lib else ""
                old_ver = _extract_version_from_url(old, pkg)
                new_ver = _extract_version_from_url(new, pkg)
                print(f"    - {old_ver} -> {new_ver}")
        return 0

    # 5. 执行替换
    errors: list[str] = []
    for file_path, replacements in files_to_update.items():
        try:
            text = file_path.read_text(encoding="utf-8")
            for old_url, new_url in replacements:
                text = text.replace(old_url, new_url)
            file_path.write_text(text, encoding="utf-8")
        except Exception as exc:
            errors.append(f"{file_path.relative_to(root)}: {exc}")

    if errors:
        print("\n替换过程中发生错误：")
        for err in errors:
            print(f"  - {err}")
        print("\n结果：部分失败")
        return 1

    print(f"\n结果：成功替换 {stats['replaced']} 处引用，涉及 {len(files_to_update)} 个文件")
    return 0


# ---------------------------------------------------------------------------
# 命令入口
# ---------------------------------------------------------------------------

def cmd_check_cdn_versions() -> int:
    """查询最新版本并对比仓库中当前引用的版本。"""
    print("CDN version check")
    print("=" * 18)

    # 查询最新版本
    print("\n查询 npm 最新版本...")
    latest_map: dict[str, str] = {}
    for lib_def in LIB_DEFINITIONS:
        name = lib_def["name"]
        pkg = lib_def["npm_package"]
        print(f"  {name} ({pkg})...", end=" ", flush=True)
        ver = _fetch_npm_latest(pkg)
        if ver:
            latest_map[name] = ver
            print(f"{ver}")
        else:
            print("查询失败")

    if not latest_map:
        print("\n[ERROR] 所有库的版本查询均失败，请检查网络连接。")
        return 1

    # 扫描仓库引用
    refs = scan_cdn_references(ROOT)

    # 输出结果
    print(f"\n仓库引用扫描结果（共 {len(refs)} 处）")
    print("-" * 40)

    issues_found = False
    for lib_def in LIB_DEFINITIONS:
        name = lib_def["name"]
        latest = latest_map.get(name, "?")
        lib_refs = [r for r in refs if r["lib"] == name]

        if not lib_refs:
            print(f"\n  {name} (npm latest: {latest})")
            print(f"    未找到引用")
            continue

        # 收集不同版本
        versions_seen: dict[str, list[str]] = {}
        for r in lib_refs:
            ver = r["version"]
            versions_seen.setdefault(ver, []).append(r["file"])

        is_consistent = len(versions_seen) == 1
        all_latest = all(v == latest for v in versions_seen)

        status = "OK" if (is_consistent and all_latest) else "NEEDS UPDATE"
        marker = "" if status == "OK" else " <-- "
        print(f"\n  {name} (npm latest: {latest}) [{status}]{marker}")
        for ver, files in versions_seen.items():
            flag = ""
            if ver != latest:
                flag = " (非最新)"
                issues_found = True
            elif ver == "unpinned":
                flag = " (未锁定版本)"
                issues_found = True
            print(f"    @{ver or '(无版本号)'} : {len(files)} 个文件{flag}")
            for f in sorted(set(files)):
                print(f"      - {f}")

    print()
    if issues_found:
        print("结果：发现版本不一致或非最新引用")
        print("  运行以下命令可一键升级到最新版本：")
        print("    python scripts/project_tools.py update-cdn-versions")
        print("  或先预览变更（不实际写入）：")
        print("    python scripts/project_tools.py update-cdn-versions --dry-run")
        return 0
    else:
        print("结果：通过（所有引用均为最新且一致）")
        return 0


def cmd_update_cdn_versions(dry_run: bool = False) -> int:
    """查询最新版本并替换仓库中所有 CDN 引用。"""
    action = "CDN version update (DRY RUN)" if dry_run else "CDN version update"
    print(f"{action}")
    print("=" * len(action))
    return replace_cdn_references(ROOT, dry_run=dry_run)
