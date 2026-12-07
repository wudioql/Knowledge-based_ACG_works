"""CDN 库管理（多源 + 按库大版本策略版）。

能力概览：
1. 多源识别：jsdelivr（含 fastly / gcore 镜像域）、unpkg、staticfile、cdnjs，
   可扫描并同步维护各手册 `_shared/script.js`（以及默认包含的 `agent-kit` 起步骨架）
   中的多 CDN 容错链。
2. 按库大版本策略（`_data/cdn-policy.json`）：
   - 支持单库独立配置大版本约束：`latest`、`11`（或 `11.x`）、`<12`、`<=11`；
   - 写入文件时始终解析为满足约束的最新三位稳定版（`x.y.z`），严格遵守仓库的
     `cdn-pin` 锁定约定（过滤 alpha / beta / rc 等预发布版本）；
   - 当 npm 存在被策略挡住的更新大版本时，状态保持 OK 并给出温和提示。
3. 单库管理与临时覆盖：支持通过 `--lib` 仅检查/同步指定库（不查询、不探测其他库），
   支持 `--constraint` 单次临时覆盖（支持升级与降级），也支持 `--ignore-policy`。
4. 跨源一致性检查与 `--probe` 可达性探测：Range GET 实测状态码（带会话缓存），
   抓出跨源/跨文件版本不一致、未锁定版本、404 死链；未探测时不误报“可达”。
5. 保源保路径替换与异常修复：
   - 按精确文本偏移替换，避免子串误替换；
   - 目标版本在原源缺失时按 `--on-missing` 处置：`swap`（默认换等价源，避免同文件重复）、
     `skip`（该库本次不改版本，仅修死链）、`abort`（阻止退出）；
   - 支持 `fix`（仅修复跨源不一致与 404 死链，不顺带升降级）。
6. 交互式子菜单（`run_cdn_menu`）：
   - 检查后仅在确实存在可同步变更或异常引用时才提示预览/执行；
   - 全部符合策略且健康时直接结束，不再死板追问是否更新；
   - 所有写入操作均先展示预览再确认。

数据源：npm registry (https://registry.npmjs.org/)，仅使用 Python 标准库。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Iterable

try:  # 作为包模块使用（仓库内）
    from .common import ROOT, ask_yes_no as _ask_yes_no, pause_before_menu as _pause
except ImportError:  # 独立运行（测试 / 临时扫描）
    from common import ROOT, ask_yes_no as _ask_yes_no, pause_before_menu as _pause

# ---------------------------------------------------------------------------
# CDN 源定义
# ---------------------------------------------------------------------------

# kind = "npm"：URL 形如 {origin}/{pkg}@{ver}/{entry}（entry 为包内路径）
# kind = "flat"：URL 形如 {origin}/{pkg}/{ver}/{entry}（自维护目录，路径与 npm 无稳定映射）
CDN_SOURCES: dict[str, dict] = {
    "jsdelivr": {
        "kind": "npm",
        "origin_re": r"https://cdn\.jsdelivr\.net/npm",
        "template": "https://cdn.jsdelivr.net/npm/{pkg}@{ver}/{entry}",
    },
    "jsdelivr-fastly": {
        "kind": "npm",
        "origin_re": r"https://fastly\.jsdelivr\.net/npm",
        "template": "https://fastly.jsdelivr.net/npm/{pkg}@{ver}/{entry}",
    },
    "jsdelivr-gcore": {
        "kind": "npm",
        "origin_re": r"https://gcore\.jsdelivr\.net/npm",
        "template": "https://gcore.jsdelivr.net/npm/{pkg}@{ver}/{entry}",
    },
    "unpkg": {
        "kind": "npm",
        "origin_re": r"https://unpkg\.com",
        "template": "https://unpkg.com/{pkg}@{ver}/{entry}",
    },
    "staticfile": {
        "kind": "flat",
        "origin_re": r"https://cdn\.staticfile\.org",
        "template": "https://cdn.staticfile.org/{pkg}/{ver}/{entry}",
    },
    "cdnjs": {
        "kind": "flat",
        "origin_re": r"https://cdnjs\.cloudflare\.com/ajax/libs",
        "template": "https://cdnjs.cloudflare.com/ajax/libs/{pkg}/{ver}/{entry}",
    },
}

# 死源换源时的候选顺序：优先与 jsdelivr 主域相互独立的镜像（fastly/gcore），
# 再 cdnjs / unpkg；jsdelivr 主域垫底（若原源就是 jsdelivr 则自然保持原位）。
SWAP_PREFERENCE: list[str] = [
    "jsdelivr-fastly", "jsdelivr-gcore", "cdnjs", "unpkg", "jsdelivr",
]

# 手册方案 B 默认推荐源（与 agent-kit check_structure.py 的 cdn-source 白名单一致）；
# CDN_SOURCES 与 SWAP_PREFERENCE 保留全部可用源供扫描识别与双源故障时应急换源。
POLICY_PREFERRED_SOURCES: frozenset[str] = frozenset({"jsdelivr", "jsdelivr-fastly"})

# 扫描时跳过的目录名
_SKIP_DIR_NAMES: frozenset[str] = frozenset({
    ".git",
    ".agent-audits",
    ".cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
})

# ---------------------------------------------------------------------------
# 库定义（每库登记若干"产物"；同一产物在每个源上的路径由源类型自动翻译：
# npm 型源用 npm_entry（包内路径），扁平型源用 flat_entry（文件名））
# ---------------------------------------------------------------------------

LIB_DEFINITIONS: list[dict] = [
    {
        "name": "ECharts",
        "npm_package": "echarts",
        "aliases": ("echarts",),
        "products": [
            {
                "key": "echarts.min.js",
                "npm_entry": "dist/echarts.min.js",
                "flat_entry": "echarts.min.js",
            },
        ],
    },
    {
        "name": "Mermaid",
        "npm_package": "mermaid",
        "aliases": ("mermaid",),
        "products": [
            {
                "key": "mermaid.min.js",
                "npm_entry": "dist/mermaid.min.js",
                "flat_entry": "mermaid.min.js",
            },
            {
                "key": "mermaid.esm.min.mjs",
                "npm_entry": "dist/mermaid.esm.min.mjs",
                "flat_entry": "mermaid.esm.min.mjs",
            },
        ],
        # 实测备注：staticfile 对 mermaid 收录停在 10.9.x、
        # cdnjs 落后于 npm，新版本建议 --probe 后再定回退链成员。
    },
    {
        "name": "SVG.js",
        "npm_package": "@svgdotjs/svg.js",
        "aliases": ("svg.js", "svgjs", "svg", "@svgdotjs/svg.js"),
        "products": [
            {
                "key": "svg.min.js",
                "npm_entry": "dist/svg.min.js",
                "flat_entry": "svg.min.js",
            },
        ],
    },
]

_LIB_MAP: dict[str, dict] = {lib["name"]: lib for lib in LIB_DEFINITIONS}

_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_CONSTRAINT_EXACT_RE = re.compile(r"^(\d+)(?:\.x)?$")
_CONSTRAINT_LT_RE = re.compile(r"^<\s*(\d+)(?:\.x)?$")
_CONSTRAINT_LTE_RE = re.compile(r"^<=\s*(\d+)(?:\.x)?$")

_DEFAULT_CLI = "python scripts/project_tools.py manage-cdn"


def entry_for_source(lib_def: dict, source: str, product_key: str) -> str | None:
    """产物在某源上的实际路径；该源不承载此产物时返回 None。"""
    product = next(
        (p for p in lib_def["products"] if p["key"] == product_key), None
    )
    if product is None:
        return None
    kind = CDN_SOURCES[source]["kind"]
    return product["npm_entry"] if kind == "npm" else product["flat_entry"]


def is_scaffold_file(rel_path: str) -> bool:
    """判断相对路径是否属于 agent-kit 骨架/工具链目录。"""
    return rel_path.replace("\\", "/").startswith("agent-kit/")


def resolve_lib_name(raw: str) -> str:
    """将用户输入的库名/别名解析为规范库名（大小写不敏感）。"""
    token = raw.strip().lower()
    for lib in LIB_DEFINITIONS:
        candidates = {lib["name"].lower(), lib["npm_package"].lower(), *lib.get("aliases", ())}
        if token in candidates:
            return lib["name"]
    valid = "、".join(lib["name"] for lib in LIB_DEFINITIONS)
    raise ValueError(f"未知的 CDN 库「{raw}」，可选值：{valid}")


def resolve_lib_names(raw_libs: str | Iterable[str] | None) -> list[str] | None:
    """解析多个库名（支持逗号/中文逗号分隔与重复传参）；None 表示全部。"""
    if raw_libs is None:
        return None
    items = [raw_libs] if isinstance(raw_libs, str) else list(raw_libs)
    tokens: list[str] = []
    for item in items:
        for part in re.split(r"[,，]", str(item)):
            part = part.strip()
            if part:
                tokens.append(part)
    if not tokens:
        return None
    out: list[str] = []
    for tok in tokens:
        name = resolve_lib_name(tok)
        if name not in out:
            out.append(name)
    return out


# ---------------------------------------------------------------------------
# 版本号与大版本约束
# ---------------------------------------------------------------------------


def parse_semver(version: str) -> tuple[int, int, int] | None:
    """解析三位稳定版本号 x.y.z；不匹配（如 unpinned 或预发布版）返回 None。"""
    m = _SEMVER_RE.match(version.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def classify_version_change(current: str, target: str) -> str:
    """判断单个引用从 current 到 target 的变更类型。

    返回值："same" / "pin" / "upgrade" / "downgrade" / "change"。
    """
    if current == target:
        return "same"
    if current == "unpinned":
        return "pin"
    cur_t = parse_semver(current)
    tgt_t = parse_semver(target)
    if cur_t is not None and tgt_t is not None:
        if tgt_t > cur_t:
            return "upgrade"
        if tgt_t < cur_t:
            return "downgrade"
        return "same"
    return "change"


def parse_constraint(raw: str) -> tuple[str, int | None]:
    """解析大版本约束表达式，返回 (op, major)。

    op 取值：
      - "latest" : 跟随 npm 最新稳定版
      - "eq"     : 指定大版本（如 "11" / "11.x"）
      - "lt"     : 小于某大版本（如 "<12"）
      - "lte"    : 小于等于某大版本（如 "<=11"）
    """
    text = raw.strip().lower()
    if text in ("", "latest", "*"):
        return ("latest", None)
    m = _CONSTRAINT_EXACT_RE.match(text)
    if m:
        return ("eq", int(m.group(1)))
    m = _CONSTRAINT_LTE_RE.match(text)
    if m:
        return ("lte", int(m.group(1)))
    m = _CONSTRAINT_LT_RE.match(text)
    if m:
        major = int(m.group(1))
        if major < 1:
            raise ValueError(f"无效的大版本约束「{raw}」：<N 中的 N 必须 >= 1")
        return ("lt", major)
    raise ValueError(
        f"无效的大版本约束「{raw}」。仅支持大版本粒度，示例：latest、11（或 11.x）、<12、<=11"
    )


def normalize_constraint(raw: str) -> str:
    """将大版本约束规范化为持久化格式。"""
    op, major = parse_constraint(raw)
    if op == "latest":
        return "latest"
    if op == "eq":
        return str(major)
    if op == "lt":
        return f"<{major}"
    return f"<={major}"


def format_constraint(constraint: str) -> str:
    """用于展示的大版本约束文案（如 '11' 显示为 '11.x'）。"""
    op, major = parse_constraint(constraint)
    if op == "latest":
        return "latest"
    if op == "eq":
        return f"{major}.x"
    if op == "lt":
        return f"<{major}"
    return f"<={major}"


# ---------------------------------------------------------------------------
# 策略文件读写（_data/cdn-policy.json）
# ---------------------------------------------------------------------------


def policy_path_for(root: Path | None = None) -> Path:
    return (root or ROOT) / "_data" / "cdn-policy.json"


def default_cdn_policy() -> dict[str, dict[str, str]]:
    return {
        lib["name"]: {"constraint": "latest", "reason": ""}
        for lib in LIB_DEFINITIONS
    }


def load_cdn_policy(root: Path | None = None) -> dict[str, dict[str, str]]:
    """读取 `_data/cdn-policy.json`；文件不存在时返回全 latest 默认策略。"""
    policy = default_cdn_policy()
    path = policy_path_for(root)
    if not path.exists():
        return policy
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"读取策略文件 {path} 失败：{exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"策略文件 {path} 顶层必须是 JSON 对象。")

    for key, entry in raw.items():
        try:
            canonical = resolve_lib_name(str(key))
        except ValueError:
            continue  # 忽略未登记的扩展键，避免阻断正常流程
        if isinstance(entry, str):
            constraint = normalize_constraint(entry)
            reason = ""
        elif isinstance(entry, dict):
            constraint = normalize_constraint(str(entry.get("constraint", "latest")))
            reason = str(entry.get("reason", "") or "").strip()
        else:
            raise ValueError(f"策略文件 {path} 中「{key}」的格式无效，应为对象或约束字符串。")
        policy[canonical] = {"constraint": constraint, "reason": reason}
    return policy


def save_cdn_policy(
    policy: dict[str, dict[str, str]], root: Path | None = None
) -> Path:
    """将规范化后的策略写入 `_data/cdn-policy.json`。"""
    path = policy_path_for(root)
    ordered: dict[str, dict[str, str]] = {}
    for lib in LIB_DEFINITIONS:
        name = lib["name"]
        entry = policy.get(name, {})
        constraint = normalize_constraint(str(entry.get("constraint", "latest")))
        reason = str(entry.get("reason", "") or "").strip()
        ordered[name] = {"constraint": constraint, "reason": reason}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


# ---------------------------------------------------------------------------
# npm registry 查询（带会话缓存）
# ---------------------------------------------------------------------------

_NPM_REGISTRY = "https://registry.npmjs.org/"
_NPM_ABBREV_ACCEPT = "application/vnd.npm.install-v1+json"
_PROBE_UA = "Mozilla/5.0 (compatible; kbacg-cdn-tools/3.0)"

_NPM_META_CACHE: dict[str, dict] = {}
_PROBE_CACHE: dict[str, tuple[str, str]] = {}


def clear_cdn_caches() -> None:
    """清空本次运行中的 npm 元数据缓存与 URL 探测缓存。"""
    _NPM_META_CACHE.clear()
    _PROBE_CACHE.clear()


def fetch_npm_package_info(package: str, use_cache: bool = True) -> dict | None:
    """从 npm registry 获取包的稳定版本索引（按大版本归并最高稳定版）。

    返回：
        {
            "latest": "12.4.1",              # dist-tags.latest（若为稳定版）或最高稳定版
            "by_major": {12: "12.4.1", ...}, # 每个大版本的最新稳定版 x.y.z
            "majors": [12, 11, 10, ...],     # 降序排列的大版本号列表
        }
    """
    if use_cache and package in _NPM_META_CACHE:
        return _NPM_META_CACHE[package]

    url = f"{_NPM_REGISTRY}{package}"
    req = urllib.request.Request(
        url,
        headers={"Accept": _NPM_ABBREV_ACCEPT, "User-Agent": _PROBE_UA},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        print(f"  [WARN] 查询 {package} 失败：{exc}")
        return None

    versions_dict = data.get("versions")
    if not isinstance(versions_dict, dict):
        print(f"  [WARN] 查询 {package} 返回数据缺少 versions 字段")
        return None

    best_by_major: dict[int, tuple[tuple[int, int, int], str]] = {}
    highest: tuple[tuple[int, int, int], str] | None = None
    for ver in versions_dict.keys():
        parsed = parse_semver(str(ver))
        if parsed is None:
            continue  # 跳过 alpha / beta / rc 等预发布版本
        major = parsed[0]
        if major not in best_by_major or parsed > best_by_major[major][0]:
            best_by_major[major] = (parsed, str(ver))
        if highest is None or parsed > highest[0]:
            highest = (parsed, str(ver))

    if not best_by_major or highest is None:
        print(f"  [WARN] {package} 未找到任何三位稳定版本")
        return None

    dist_tags = data.get("dist-tags") or {}
    tag_latest = str(dist_tags.get("latest", "")).strip()
    latest = tag_latest if parse_semver(tag_latest) is not None else highest[1]

    info = {
        "latest": latest,
        "by_major": {m: item[1] for m, item in best_by_major.items()},
        "majors": sorted(best_by_major.keys(), reverse=True),
    }
    if use_cache:
        _NPM_META_CACHE[package] = info
    return info


def resolve_version_by_constraint(pkg_info: dict, constraint: str) -> str | None:
    """按大版本约束从 npm 元数据中选出目标三位稳定版本号。"""
    op, major = parse_constraint(constraint)
    by_major: dict[int, str] = pkg_info["by_major"]
    majors: list[int] = pkg_info["majors"]  # 已按降序排列
    if op == "latest":
        return pkg_info["latest"]
    if op == "eq":
        return by_major.get(major)  # type: ignore[arg-type]
    if op == "lt":
        for m in majors:
            if m < major:  # type: ignore[operator]
                return by_major[m]
        return None
    if op == "lte":
        for m in majors:
            if m <= major:  # type: ignore[operator]
                return by_major[m]
        return None
    return None


def _fetch_npm_latest(package: str) -> str | None:
    """兼容旧调用：获取指定 npm 包的最新稳定版本号。"""
    info = fetch_npm_package_info(package)
    return info["latest"] if info else None


# ---------------------------------------------------------------------------
# 可达性探测（带缓存：同一条 URL 在一次运行中只探测一次）
# ---------------------------------------------------------------------------


def probe_url(url: str, timeout: int = 12, use_cache: bool = True) -> tuple[str, str]:
    """对 CDN URL 发 Range GET，返回 (状态, 说明)。

    状态取值："OK" / "DEAD"（404、410 等明确不可用）/ "REDIR"（跳转，提示核对）
    / "UNKNOWN"（网络异常，无法判定）。
    """
    if use_cache and url in _PROBE_CACHE:
        return _PROBE_CACHE[url]
    req = urllib.request.Request(
        url, headers={"User-Agent": _PROBE_UA, "Range": "bytes=0-99"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.getcode()
            final = resp.geturl()
            if code and code < 400:
                if final == url:
                    result = ("OK", "")
                else:
                    result = ("REDIR", f"重定向至 {final}")
            else:
                result = ("UNKNOWN", f"HTTP {code}")
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            result = ("DEAD", f"HTTP {exc.code}")
        elif exc.code in (301, 302, 303, 307, 308):
            result = ("REDIR", f"HTTP {exc.code}")
        else:
            result = ("UNKNOWN", f"HTTP {exc.code}")
    except (urllib.error.URLError, OSError) as exc:
        result = ("UNKNOWN", str(exc)[:60])
    if use_cache:
        _PROBE_CACHE[url] = result
    return result


# ---------------------------------------------------------------------------
# 仓库扫描
# ---------------------------------------------------------------------------


def _lib_patterns(lib_def: dict) -> list[tuple[str, str, str, re.Pattern]]:
    """为库生成 (source, product_key, entry, pattern) 列表。"""
    out: list[tuple[str, str, str, re.Pattern]] = []
    pkg_esc = re.escape(lib_def["npm_package"])
    for source, spec in CDN_SOURCES.items():
        for product in lib_def["products"]:
            entry = (
                product["npm_entry"] if spec["kind"] == "npm"
                else product["flat_entry"]
            )
            entry_esc = re.escape(entry)
            boundary = r"(?![\w.\-])"
            if spec["kind"] == "npm":
                pat = re.compile(
                    rf"{spec['origin_re']}/{pkg_esc}(?:@([^/\"'\s)]+))?/{entry_esc}{boundary}"
                )
            else:
                pat = re.compile(
                    rf"{spec['origin_re']}/{pkg_esc}/([^/\"'\s)]+)/{entry_esc}{boundary}"
                )
            out.append((source, product["key"], entry, pat))
    return out


def _build_unknown_patterns() -> tuple[re.Pattern, re.Pattern]:
    npm_origins = "|".join(
        s["origin_re"] for s in CDN_SOURCES.values() if s["kind"] == "npm"
    )
    flat_origins = "|".join(
        s["origin_re"] for s in CDN_SOURCES.values() if s["kind"] == "flat"
    )
    npm_pat = re.compile(
        rf"(?P<src>{npm_origins})/(?P<pkg>(?:@[\w.\-]+/)?[\w.\-]+)"
        rf"(?:@(?P<ver>[^/\"'\s)]+))?/(?P<entry>[^\"'\s)]+\.(?:js|mjs|css))(?![\w.\-])"
    )
    flat_pat = re.compile(
        rf"(?P<src>{flat_origins})/(?P<pkg>[^/\"'\s)]+)/"
        rf"(?P<ver>[^/\"'\s)]+)/(?P<entry>[^\"'\s)]+\.(?:js|mjs|css))(?![\w.\-])"
    )
    return npm_pat, flat_pat


_UNKNOWN_NPM_RE, _UNKNOWN_FLAT_RE = _build_unknown_patterns()


def _should_skip(rel_parts: tuple[str, ...]) -> bool:
    return any(part in _SKIP_DIR_NAMES for part in rel_parts[:-1])


def scan_cdn_references(
    root: Path | None = None,
    *,
    include_scaffold: bool = True,
) -> list[dict]:
    """扫描仓库中所有 HTML / JS 文件，返回全部 CDN 引用记录。

    每条记录格式：{
        "lib": "ECharts",            # 库名（"@unknown" = 未登记库）
        "source": "jsdelivr",        # CDN 源
        "product": "echarts.min.js", # 产物键（跨源路径翻译的依据）
        "entry": "dist/echarts.min.js",
        "file": "doc/xxx/_shared/script.js",
        "line": 42,
        "start": 180,
        "end": 238,
        "match": "https://...",
        "version": "6.1.0",          # "unpinned" 表示未锁定版本
        "is_scaffold": False,        # 是否位于 agent-kit/ 下
    }
    """
    root = root or ROOT
    results: list[dict] = []
    target_files = sorted(
        {p for ext in ("*.html", "*.js") for p in root.rglob(ext) if p.is_file()}
    )
    lib_pats = [(lib, *sp) for lib in LIB_DEFINITIONS for sp in _lib_patterns(lib)]

    for target_file in target_files:
        rel_path = target_file.relative_to(root)
        if _should_skip(rel_path.parts):
            continue
        rel = rel_path.as_posix()
        scaffold = is_scaffold_file(rel)
        if scaffold and not include_scaffold:
            continue
        try:
            text = target_file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        known_spans: set[tuple[int, int]] = set()
        for lib_def, source, product_key, entry, pat in lib_pats:
            for m in pat.finditer(text):
                version = m.group(1) or "unpinned"
                line_num = text[: m.start()].count("\n") + 1
                known_spans.add((m.start(), m.end()))
                results.append(
                    {
                        "lib": lib_def["name"],
                        "source": source,
                        "product": product_key,
                        "entry": entry,
                        "file": rel,
                        "line": line_num,
                        "start": m.start(),
                        "end": m.end(),
                        "match": m.group(0),
                        "version": version,
                        "is_scaffold": scaffold,
                    }
                )
        # 未登记库发现（只在 HTML/JS 的外链里找 npm 型 / flat 型引用）
        for m in (*_UNKNOWN_NPM_RE.finditer(text), *_UNKNOWN_FLAT_RE.finditer(text)):
            span = (m.start(), m.end())
            if span in known_spans:
                continue
            line_num = text[: m.start()].count("\n") + 1
            results.append(
                {
                    "lib": "@unknown",
                    "source": m.group("src"),
                    "product": m.group("entry"),
                    "entry": m.group("entry"),
                    "file": rel,
                    "line": line_num,
                    "start": m.start(),
                    "end": m.end(),
                    "match": m.group(0),
                    "version": m.group("ver") or "unpinned",
                    "is_scaffold": scaffold,
                }
            )
    return results


def summarize_local_versions(
    root: Path | None = None, *, include_scaffold: bool = True
) -> dict[str, list[str]]:
    """快速扫描各已登记库在本地出现的版本集合（不联网）。"""
    refs = [
        r for r in scan_cdn_references(root, include_scaffold=include_scaffold)
        if r["lib"] != "@unknown"
    ]
    out: dict[str, set[str]] = defaultdict(set)
    for r in refs:
        out[r["lib"]].add(r["version"])
    return {name: sorted(vers) for name, vers in out.items()}


# ---------------------------------------------------------------------------
# URL 重建（保源保路径）
# ---------------------------------------------------------------------------


def build_url(lib_def: dict, source: str, entry: str, version: str) -> str:
    spec = CDN_SOURCES[source]
    return spec["template"].format(
        pkg=lib_def["npm_package"], ver=version, entry=entry
    )


# ---------------------------------------------------------------------------
# 策略展示 / 修改
# ---------------------------------------------------------------------------


def cmd_show_cdn_policy(
    root: Path | None = None, *, include_scaffold: bool = True
) -> int:
    """打印当前 `_data/cdn-policy.json` 策略及本地实际版本。"""
    root = root or ROOT
    try:
        policy = load_cdn_policy(root)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1
    local = summarize_local_versions(root, include_scaffold=include_scaffold)
    path = policy_path_for(root)
    exists_note = "" if path.exists() else "（尚未创建，当前使用默认策略）"
    print(f"CDN 大版本策略（{path.relative_to(root).as_posix()}）{exists_note}")
    print("=" * 44)
    for lib in LIB_DEFINITIONS:
        name = lib["name"]
        entry = policy[name]
        c_disp = format_constraint(entry["constraint"])
        vers = local.get(name, [])
        if not vers:
            local_s = "未引用"
        elif len(vers) == 1:
            local_s = f"@{vers[0]}"
        else:
            local_s = "不一致：" + ", ".join(f"@{v}" for v in vers)
        print(f"  - {name:<8} | 策略：{c_disp:<8} | 本地：{local_s}")
        if entry["reason"]:
            print(f"    备注：{entry['reason']}")
    print("\n支持的约束格式：latest、11（或 11.x）、<12、<=11")
    return 0


def cmd_set_cdn_policy(
    lib: str,
    constraint: str,
    reason: str | None = None,
    root: Path | None = None,
) -> int:
    """修改单个库的大版本策略并写入 `_data/cdn-policy.json`。"""
    root = root or ROOT
    try:
        canonical = resolve_lib_name(lib)
        norm = normalize_constraint(constraint)
        policy = load_cdn_policy(root)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1

    old_entry = policy[canonical]
    if reason is not None:
        new_reason = reason.strip()
    elif norm == old_entry["constraint"]:
        new_reason = old_entry["reason"]
    else:
        new_reason = ""

    policy[canonical] = {"constraint": norm, "reason": new_reason}
    path = save_cdn_policy(policy, root)
    print(
        f"已更新策略：{canonical}  {format_constraint(old_entry['constraint'])} -> {format_constraint(norm)}"
    )
    if new_reason:
        print(f"备注：{new_reason}")
    print(f"已写入：{path.relative_to(root).as_posix()}")
    print(f"提示：如需按新策略同步仓库引用，请运行：{_DEFAULT_CLI} sync --lib {canonical.lower()} --dry-run")
    return 0


# ---------------------------------------------------------------------------
# 结构化检查
# ---------------------------------------------------------------------------


def inspect_cdn_versions(
    root: Path | None = None,
    *,
    probe: bool = False,
    libs: str | Iterable[str] | None = None,
    ignore_policy: bool = False,
    constraint_override: str | None = None,
    include_scaffold: bool = True,
    verbose_query: bool = True,
) -> dict:
    """执行 CDN 版本检查并返回结构化报告（供 CLI 与交互菜单共用）。"""
    root = root or ROOT
    selected = resolve_lib_names(libs)
    norm_override = (
        normalize_constraint(constraint_override)
        if constraint_override is not None
        else None
    )
    if norm_override is not None and (selected is None or len(selected) != 1):
        raise ValueError("使用 --constraint 临时覆盖时，请通过 --lib 指定单个库（如 --lib mermaid）。")

    policy = load_cdn_policy(root)
    all_refs = scan_cdn_references(root, include_scaffold=include_scaffold)
    unknown_refs = [r for r in all_refs if r["lib"] == "@unknown"]
    known_all = [r for r in all_refs if r["lib"] != "@unknown"]

    if selected is not None:
        known = [r for r in known_all if r["lib"] in selected]
        present_set = {r["lib"] for r in known}
        missing_libs = [name for name in selected if name not in present_set]
        libs_present = [name for name in selected if name in present_set]
    else:
        known = known_all
        present_set = {r["lib"] for r in known}
        missing_libs = []
        libs_present = [lib["name"] for lib in LIB_DEFINITIONS if lib["name"] in present_set]

    report: dict = {
        "root": root,
        "probed": probe,
        "include_scaffold": include_scaffold,
        "ignore_policy": ignore_policy,
        "constraint_override": norm_override,
        "selected_libs": selected,
        "libs_present": libs_present,
        "missing_libs": missing_libs,
        "total_known_refs": len(known),
        "source_count": len({r["source"] for r in known}),
        "scaffold_ref_count": sum(1 for r in known if r["is_scaffold"]),
        "entries": [],
        "unknown_refs": unknown_refs if selected is None else [],
        "query_failed": [],
        "has_error": False,
        "has_version_change": False,
        "has_dead": False,
        "has_inconsistent": False,
        "has_newer_major": False,
        "needs_action": False,
        "all_failed": False,
    }

    if not libs_present:
        return report

    if verbose_query:
        print("\n查询 npm 版本信息...")
    pkg_infos: dict[str, dict] = {}
    for name in libs_present:
        lib_def = _LIB_MAP[name]
        if verbose_query:
            print(f"  {name} ({lib_def['npm_package']})...", end=" ", flush=True)
        info = fetch_npm_package_info(lib_def["npm_package"])
        if info:
            pkg_infos[name] = info
            if verbose_query:
                print(f"latest {info['latest']}")
        else:
            report["query_failed"].append(name)
            if verbose_query:
                print("查询失败")

    if not pkg_infos:
        report["all_failed"] = True
        return report

    for name in libs_present:
        lib_def = _LIB_MAP[name]
        lib_refs = [r for r in known if r["lib"] == name]
        pol = policy[name]
        if norm_override is not None:
            constraint = norm_override
            constraint_source = "override"
            reason = ""
        elif ignore_policy:
            constraint = "latest"
            constraint_source = "ignore-policy"
            reason = ""
        else:
            constraint = pol["constraint"]
            constraint_source = "policy"
            reason = pol["reason"]

        info = pkg_infos.get(name)
        npm_latest = info["latest"] if info else None
        target = (
            resolve_version_by_constraint(info, constraint)
            if info is not None
            else None
        )
        unresolved_reason = ""
        if info is None:
            unresolved_reason = "npm 查询失败"
        elif target is None:
            unresolved_reason = f"没有满足约束 {format_constraint(constraint)} 的稳定版本"

        versions_seen: dict[str, set[str]] = {}
        for r in lib_refs:
            versions_seen.setdefault(r["version"], set()).add(
                f"{r['source']}:{r['entry']}"
            )
        consistent = len(versions_seen) == 1
        has_unpinned = "unpinned" in versions_seen

        change_kinds: set[str] = set()
        if target is not None:
            for ver in versions_seen:
                kind = classify_version_change(ver, target)
                if kind != "same":
                    change_kinds.add(kind)

        newer_major_available = False
        if target is not None and npm_latest is not None:
            t_sem = parse_semver(target)
            l_sem = parse_semver(npm_latest)
            if t_sem and l_sem and l_sem > t_sem:
                newer_major_available = True

        probe_results: list[tuple[str, str, str, str]] = []
        dead_urls: list[str] = []
        unknown_probe_urls: list[str] = []
        if probe:
            seen_urls: dict[str, str] = {}
            for r in lib_refs:
                seen_urls.setdefault(r["match"], f"{r['file']}:{r['line']}")
            for url, where in sorted(seen_urls.items()):
                st, note = probe_url(url)
                probe_results.append((url, where, st, note))
                if st == "DEAD":
                    dead_urls.append(url)
                elif st == "UNKNOWN":
                    unknown_probe_urls.append(url)

        entry_has_error = (
            (not consistent)
            or has_unpinned
            or bool(dead_urls)
            or (info is not None and target is None)
        )
        entry_has_change = bool(change_kinds)

        if info is None:
            status = "QUERY_FAILED"
        elif entry_has_error:
            status = "ERROR"
        elif not entry_has_change:
            status = "OK"
        elif change_kinds == {"upgrade"}:
            status = "UPDATE"
        elif change_kinds == {"downgrade"}:
            status = "DOWNGRADE"
        else:
            status = "CHANGE"

        if entry_has_error:
            report["has_error"] = True
        if not consistent:
            report["has_inconsistent"] = True
        if dead_urls:
            report["has_dead"] = True
        if entry_has_change:
            report["has_version_change"] = True
        if newer_major_available:
            report["has_newer_major"] = True

        report["entries"].append(
            {
                "name": name,
                "npm_package": lib_def["npm_package"],
                "constraint": constraint,
                "constraint_source": constraint_source,
                "reason": reason,
                "npm_latest": npm_latest,
                "target_version": target,
                "pkg_info": info,
                "versions_seen": versions_seen,
                "refs": lib_refs,
                "consistent": consistent,
                "has_unpinned": has_unpinned,
                "status": status,
                "change_kinds": change_kinds,
                "newer_major_available": newer_major_available,
                "probe_results": probe_results,
                "dead_urls": dead_urls,
                "unknown_probe_urls": unknown_probe_urls,
                "unresolved_reason": unresolved_reason,
            }
        )

    report["needs_action"] = bool(report["has_error"] or report["has_version_change"])
    return report


_STATUS_LABELS = {
    "OK": "OK（符合策略）",
    "UPDATE": "可升级",
    "DOWNGRADE": "需降级",
    "CHANGE": "待同步",
    "ERROR": "ERROR（需处理）",
    "QUERY_FAILED": "查询失败",
}

_CHANGE_LABELS = {
    "upgrade": "可升级",
    "downgrade": "高于目标，将降级",
    "pin": "未锁定版本",
    "change": "与目标版本不同",
}


def print_cdn_report(report: dict, *, show_cli_hints: bool = True) -> None:
    """将 `inspect_cdn_versions()` 的结构化结果打印到终端。"""
    if report["missing_libs"]:
        print(f"\n[提示] 仓库中未找到以下指定库的引用：{', '.join(report['missing_libs'])}")

    if not report["libs_present"]:
        print("\n未找到任何已登记的 CDN 引用。")
        return

    if report["all_failed"]:
        print("\n[ERROR] 所有库的版本查询均失败，请检查网络连接。")
        return

    scope_note = (
        f"，其中骨架 {report['scaffold_ref_count']} 处"
        if report["scaffold_ref_count"]
        else ("（已排除 agent-kit 骨架）" if not report["include_scaffold"] else "")
    )
    print(
        f"\n仓库引用扫描结果（共 {report['total_known_refs']} 处，"
        f"覆盖 {report['source_count']} 个源{scope_note}）"
    )
    print("-" * 60)

    for entry in report["entries"]:
        name = entry["name"]
        c_disp = format_constraint(entry["constraint"])
        c_tag = {
            "policy": f"策略 {c_disp}",
            "override": f"临时约束 {c_disp}",
            "ignore-policy": "忽略策略（latest）",
        }[entry["constraint_source"]]
        tgt = entry["target_version"] or "?"
        latest = entry["npm_latest"] or "?"
        print(f"\n  {name}  [{c_tag} → 目标 {tgt} | npm latest: {latest}]")
        if entry["reason"]:
            print(f"    策略备注：{entry['reason']}")

        status_text = _STATUS_LABELS.get(entry["status"], entry["status"])
        extra = ""
        if not entry["consistent"]:
            extra = "  <-- 跨源/跨文件版本不一致！"
        elif entry["unresolved_reason"]:
            extra = f"  <-- {entry['unresolved_reason']}"
        print(f"    状态：{status_text}{extra}")

        for ver, uses in sorted(entry["versions_seen"].items()):
            flags: list[str] = []
            if entry["target_version"] is not None:
                kind = classify_version_change(ver, entry["target_version"])
                if kind in _CHANGE_LABELS:
                    flags.append(_CHANGE_LABELS[kind])
            elif ver == "unpinned":
                flags.append("未锁定版本")
            flag_s = f"（{'、'.join(flags)}）" if flags else ""
            files = sorted({r["file"] for r in entry["refs"] if r["version"] == ver})
            print(
                f"    @{ver} : {len(uses)} 个引用位"
                f"（{', '.join(sorted(uses))}）{flag_s}"
            )
            for f in files:
                tag = " [骨架]" if is_scaffold_file(f) else ""
                print(f"      - {f}{tag}")

        if entry["newer_major_available"]:
            print(
                f"    [提示] 受约束 {c_disp} 限制，另有更新版本 @{latest} 可选"
            )

        if report["probed"]:
            print("    可达性探测：")
            for url, where, st, note in entry["probe_results"]:
                mark = {"OK": "✓", "DEAD": "✗", "REDIR": "~", "UNKNOWN": "?"}[st]
                print(
                    f"      {mark} [{st}] {url}  ({where})"
                    f"{(' ' + note) if note else ''}"
                )

    unknown = report["unknown_refs"]
    if unknown:
        print(
            f"\n  [提醒] 发现 {len(unknown)} 处未登记的外部 CDN 引用"
            "（新增库请扩充 LIB_DEFINITIONS）："
        )
        for r in sorted(unknown, key=lambda x: (x["match"], x["file"]))[:20]:
            print(f"      - {r['match']}  ({r['file']}:{r['line']})")
        if len(unknown) > 20:
            print(f"      … 其余 {len(unknown) - 20} 处省略")

    print()
    has_unknown_probe = any(e["unknown_probe_urls"] for e in report["entries"])
    if report["probed"]:
        reach_note = "可达（部分 URL 网络未知）" if has_unknown_probe else "已探测可达"
    else:
        reach_note = "未探测可达性"

    extra_args: list[str] = []
    if report["selected_libs"]:
        extra_args.extend(f"--lib {n.lower()}" for n in report["selected_libs"])
    if report["constraint_override"]:
        extra_args.append(f'--constraint "{report["constraint_override"]}"')
    elif report["ignore_policy"]:
        extra_args.append("--ignore-policy")
    if not report["include_scaffold"]:
        extra_args.append("--exclude-scaffold")
    sync_flags = (" " + " ".join(extra_args)) if extra_args else ""

    fix_args: list[str] = []
    if report["selected_libs"]:
        fix_args.extend(f"--lib {n.lower()}" for n in report["selected_libs"])
    if not report["include_scaffold"]:
        fix_args.append("--exclude-scaffold")
    fix_flags = (" " + " ".join(fix_args)) if fix_args else ""

    if report["has_error"]:
        print("结果：发现异常引用（版本不一致、未锁定、404 死链或约束无匹配版本）")
        if report["has_version_change"]:
            print("  同时存在与目标版本不一致的库。")
        if show_cli_hints:
            print(f"  同步预览：{_DEFAULT_CLI} sync{sync_flags} --dry-run")
            if report["has_inconsistent"] or report["has_dead"]:
                print(f"  仅修异常：{_DEFAULT_CLI} fix{fix_flags} --dry-run")
        return

    if report["has_version_change"]:
        kinds = set().union(*(e["change_kinds"] for e in report["entries"]))
        if kinds == {"upgrade"}:
            desc = "有可升级的库"
        elif kinds == {"downgrade"}:
            desc = "有高于目标版本（将降级）的库"
        else:
            desc = "有待同步的库"
        print(f"结果：引用版本一致（{reach_note}），{desc}")
        if show_cli_hints:
            print(f"  预览变更：{_DEFAULT_CLI} sync{sync_flags} --dry-run")
        return

    if report["query_failed"]:
        print(
            f"结果：部分库查询失败（{', '.join(report['query_failed'])}），"
            f"其余库符合当前策略（{reach_note}）"
        )
        return

    print(f"结果：通过（各源版本一致、符合当前策略；{reach_note}）")
    if report["has_newer_major"] and show_cli_hints:
        print(f"  提示：部分库因策略限制未追至 npm 最新大版本，可用 `{_DEFAULT_CLI} policy` 查看或调整。")


def cmd_check_cdn_versions(
    root: Path | None = None,
    probe: bool = False,
    strict: bool = False,
    libs: str | Iterable[str] | None = None,
    ignore_policy: bool = False,
    constraint_override: str | None = None,
    include_scaffold: bool = True,
) -> int:
    """查询 npm 版本信息，按策略对比仓库各源引用；可选逐条探测可达性。"""
    print("CDN version check (multi-source)")
    print("=" * 32)
    try:
        report = inspect_cdn_versions(
            root=root,
            probe=probe,
            libs=libs,
            ignore_policy=ignore_policy,
            constraint_override=constraint_override,
            include_scaffold=include_scaffold,
        )
    except ValueError as exc:
        print(f"\n[ERROR] {exc}")
        return 1

    print_cdn_report(report)
    if report["all_failed"]:
        return 1
    if report["has_error"] and strict:
        print("（strict 模式返回非零退出码 2）")
        return 2
    return 0


# ---------------------------------------------------------------------------
# 变更计划生成与执行（保源保路径 + 死链换源 + 仅修异常）
# ---------------------------------------------------------------------------


def _pick_highest_pinned(versions: Iterable[str]) -> str | None:
    best: tuple[tuple[int, int, int], str] | None = None
    fallback: list[str] = []
    for ver in versions:
        if ver == "unpinned":
            continue
        parsed = parse_semver(ver)
        if parsed is not None:
            if best is None or parsed > best[0]:
                best = (parsed, ver)
        else:
            fallback.append(ver)
    if best is not None:
        return best[1]
    return sorted(fallback)[-1] if fallback else None


def plan_cdn_changes(
    root: Path | None = None,
    *,
    target_versions: dict[str, str] | None = None,
    libs: str | Iterable[str] | None = None,
    constraint_override: str | None = None,
    ignore_policy: bool = False,
    fix_only: bool = False,
    probe: bool = True,
    on_missing: str = "swap",
    fix_dead: bool = True,
    include_scaffold: bool = True,
) -> dict:
    """生成 CDN 变更计划（不写入文件）。"""
    if on_missing not in ("swap", "skip", "abort"):
        raise ValueError(f"on_missing 取值非法：{on_missing}")
    if fix_only and (constraint_override is not None or ignore_policy or target_versions):
        raise ValueError("fix-only 模式仅修复版本不一致与死链，不能同时指定目标版本或策略覆盖。")

    root = root or ROOT
    selected = resolve_lib_names(libs)
    if target_versions:
        norm_targets = {resolve_lib_name(k): str(v).strip() for k, v in target_versions.items()}
    else:
        norm_targets = {}

    norm_override = (
        normalize_constraint(constraint_override)
        if constraint_override is not None
        else None
    )
    if norm_override is not None and (selected is None or len(selected) != 1):
        raise ValueError("使用 --constraint 临时覆盖时，请通过 --lib 指定单个库（如 --lib mermaid）。")

    policy = load_cdn_policy(root)
    all_refs = [
        r for r in scan_cdn_references(root, include_scaffold=include_scaffold)
        if r["lib"] != "@unknown"
    ]
    if selected is not None:
        refs = [r for r in all_refs if r["lib"] in selected]
        present_set = {r["lib"] for r in refs}
        missing_libs = [n for n in selected if n not in present_set]
        libs_present = [n for n in selected if n in present_set]
    else:
        refs = all_refs
        present_set = {r["lib"] for r in refs}
        missing_libs = []
        libs_present = [lib["name"] for lib in LIB_DEFINITIONS if lib["name"] in present_set]

    base: dict = {
        "ok": True,
        "exit_code": 0,
        "root": root,
        "fix_only": fix_only,
        "probe": probe,
        "on_missing": on_missing,
        "fix_dead": fix_dead,
        "include_scaffold": include_scaffold,
        "missing_libs": missing_libs,
        "refs": refs,
        "libs_present": libs_present,
        "constraints": {},
        "resolved": {},
        "frozen": set(),
        "inconsistent_libs": set(),
        "plan": [],
        "unknown_blocked": 0,
        "counts": {
            "upgrade": 0,
            "downgrade": 0,
            "pin": 0,
            "change": 0,
            "unify": 0,
            "swap": 0,
            "dead_fix": 0,
            "non_policy": 0,
        },
        "files_to_update": {},
    }

    if missing_libs:
        print(f"[提示] 仓库中未找到以下指定库的引用：{', '.join(missing_libs)}")
    if not refs:
        print("未找到任何已登记的 CDN 引用。")
        return base

    # 统计各库当前版本集合（识别不一致）
    versions_by_lib: dict[str, set[str]] = defaultdict(set)
    for r in refs:
        versions_by_lib[r["lib"]].add(r["version"])
    inconsistent_libs = {
        name for name, vers in versions_by_lib.items() if len(vers) > 1
    }
    base["inconsistent_libs"] = inconsistent_libs

    # 解析目标版本（只针对本次选中的库）
    resolved: dict[str, str] = {}
    constraints_used: dict[str, str] = {}
    failed: list[str] = []
    if fix_only:
        for name in libs_present:
            highest = _pick_highest_pinned(versions_by_lib[name])
            if highest is None:
                print(
                    f"  [WARN] {name} 全部引用均未锁定版本，fix 模式无法推断目标版本；"
                    f"请改用 `{_DEFAULT_CLI} sync --lib {name.lower()}`。"
                )
                base["frozen"].add(name)
                continue
            resolved[name] = highest
            constraints_used[name] = "fix-only"
    else:
        for name in libs_present:
            if name in norm_targets:
                resolved[name] = norm_targets[name]
                constraints_used[name] = "explicit"
                continue
            if norm_override is not None:
                constraint = norm_override
            elif ignore_policy:
                constraint = "latest"
            else:
                constraint = policy[name]["constraint"]
            constraints_used[name] = constraint
            c_disp = format_constraint(constraint)
            print(f"查询 {name} ({_LIB_MAP[name]['npm_package']})（约束：{c_disp}）...")
            info = fetch_npm_package_info(_LIB_MAP[name]["npm_package"])
            if info is None:
                failed.append(name)
                continue
            ver = resolve_version_by_constraint(info, constraint)
            if ver is None:
                print(f"  [ERROR] {name} 没有满足约束 {c_disp} 的稳定版本。")
                failed.append(name)
                continue
            resolved[name] = ver
            extra = (
                f"（npm latest: {info['latest']}）"
                if ver != info["latest"]
                else ""
            )
            print(f"  -> 目标版本：{ver}{extra}")

    if failed:
        print(f"[ERROR] 无法解析以下库的目标版本：{', '.join(failed)}")
        base["ok"] = False
        base["exit_code"] = 1
        return base

    base["resolved"] = resolved
    base["constraints"] = constraints_used

    # 同文件同产物的既有源集合（换源时动态维护，避免换出重复的回退项）
    file_sources: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for r in refs:
        file_sources[(r["file"], r["lib"], r["product"])].add(r["source"])

    # ---- 阶段 A：仅对"实际会变更版本"的 (库, 源, 产物) 探测目标 URL ----
    lacking: set[str] = set()
    target_pairs_to_probe: list[tuple[str, str, str, str, str]] = []
    for name in libs_present:
        if name in base["frozen"]:
            continue
        lib_def = _LIB_MAP[name]
        seen_pairs: set[tuple[str, str]] = set()
        for r in refs:
            if r["lib"] != name:
                continue
            pair = (r["source"], r["product"])
            if pair in seen_pairs:
                continue
            entry = entry_for_source(lib_def, r["source"], r["product"])
            if entry is None:
                continue
            target_url = build_url(lib_def, r["source"], entry, resolved[name])
            if target_url != r["match"]:
                seen_pairs.add(pair)
                target_pairs_to_probe.append((name, r["source"], r["product"], entry, target_url))

    if probe and target_pairs_to_probe:
        print("\n替换前探测（仅探测将变更的目标 URL）...")
        for name, source, _product_key, entry, target_url in target_pairs_to_probe:
            st, note = probe_url(target_url)
            mark = {"OK": "✓", "DEAD": "✗", "REDIR": "~", "UNKNOWN": "?"}[st]
            print(
                f"  {mark} {name} @{resolved[name]} {source}（{entry}）[{st}]"
                f"{(' ' + note) if note else ''}"
            )
            if st == "DEAD":
                lacking.add(name)

    if lacking and probe:
        print(f"\n目标版本在部分源不可用：{', '.join(sorted(lacking))}")
        if on_missing == "abort":
            print("[ABORT] 已按 --on-missing abort 阻止替换。")
            print("        可调整约束 / 手动处理，或改用 --on-missing swap（换等价源）/ skip（跳过该库）。")
            base["ok"] = False
            base["exit_code"] = 1
            return base

    frozen: set[str] = set(base["frozen"])
    if lacking and on_missing == "skip":
        frozen |= lacking
        print(
            f"  [skip] 以下库本次不改版本（保持各引用当前版本，仅修复死链）："
            f"{', '.join(sorted(lacking))}"
        )
    base["frozen"] = frozen

    # ---- 阶段 B：逐引用生成变更计划 ----
    plan: list[dict] = []
    unknown_blocked = 0
    if probe and fix_dead and not target_pairs_to_probe:
        print("\n探测现有引用可达性...")

    for r in refs:
        lib_def = _LIB_MAP[r["lib"]]
        desired_ver = r["version"] if r["lib"] in frozen else resolved[r["lib"]]
        if desired_ver == "unpinned":
            continue
        same_source_url = build_url(lib_def, r["source"], r["entry"], desired_ver)
        need_ver_change = same_source_url != r["match"]
        change_kind = classify_version_change(r["version"], desired_ver)
        is_unify = need_ver_change and (r["lib"] in inconsistent_libs)

        dead_cur = False
        if probe and fix_dead:
            cur_st, _ = probe_url(r["match"])
            dead_cur = cur_st == "DEAD"
            if dead_cur:
                print(f"  ✗ 发现死链：{r['match']}  ({r['file']}:{r['line']})")

        if not need_ver_change and not (dead_cur and fix_dead):
            continue

        taken = file_sources[(r["file"], r["lib"], r["product"])]
        candidates = [r["source"]] + [s for s in SWAP_PREFERENCE if s != r["source"]]
        chosen = None
        saw_unknown = False
        for cand in candidates:
            if cand != r["source"] and cand in taken:
                continue
            cand_entry = entry_for_source(lib_def, cand, r["product"])
            if cand_entry is None:
                continue
            cand_url = build_url(lib_def, cand, cand_entry, desired_ver)
            if cand_url == r["match"]:
                continue  # 原 URL 已是死链，必须换源
            if not probe:
                chosen = (cand, cand_url)
                break
            st, _ = probe_url(cand_url)
            if st == "OK":
                chosen = (cand, cand_url)
                break
            if st == "UNKNOWN":
                saw_unknown = True

        if chosen is None:
            if saw_unknown:
                unknown_blocked += 1
            if dead_cur:
                print(f"  [WARN] 死链无法自动修复（无可用等价源），保持原样：{r['match']}")
            else:
                print(f"  [WARN] 目标 URL 无法确认可用，保持原样：{r['match']}")
            continue

        cand, cand_url = chosen
        swapped = cand != r["source"]
        if swapped:
            taken.discard(r["source"])
            taken.add(cand)
            if cand not in POLICY_PREFERRED_SOURCES:
                print(
                    f"  [WARN] 应急换源至「{cand}」（不在方案 B 默认白名单 jsdelivr / jsdelivr-fastly 内，"
                    f"将触发 check_structure.py 的 cdn-source 警告）：{r['file']}:{r['line']} -> {cand_url}"
                )

        plan.append(
            {
                "ref": r,
                "desired_version": desired_ver,
                "new_url": cand_url,
                "new_source": cand,
                "bump": need_ver_change,
                "change_kind": change_kind,
                "unify": is_unify,
                "dead_fix": dead_cur,
                "swapped": swapped,
            }
        )

    counts = {
        "upgrade": sum(1 for p in plan if p["change_kind"] == "upgrade"),
        "downgrade": sum(1 for p in plan if p["change_kind"] == "downgrade"),
        "pin": sum(1 for p in plan if p["change_kind"] == "pin"),
        "change": sum(1 for p in plan if p["change_kind"] == "change"),
        "unify": sum(1 for p in plan if p["unify"]),
        "swap": sum(1 for p in plan if p["swapped"]),
        "dead_fix": sum(1 for p in plan if p["dead_fix"]),
        "non_policy": sum(
            1 for p in plan
            if p["swapped"] and p["new_source"] not in POLICY_PREFERRED_SOURCES
        ),
    }
    files_to_update: dict[Path, list[dict]] = defaultdict(list)
    for p in plan:
        files_to_update[root / p["ref"]["file"]].append(p)

    base["plan"] = plan
    base["unknown_blocked"] = unknown_blocked
    base["counts"] = counts
    base["files_to_update"] = dict(files_to_update)
    return base


def _format_plan_reasons(p: dict) -> str:
    reasons: list[str] = []
    if p["dead_fix"]:
        reasons.append("死链修复")
    kind_text = {
        "upgrade": "升级",
        "downgrade": "降级",
        "pin": "锁定版本",
        "change": "变更版本",
    }.get(p["change_kind"])
    if kind_text:
        if p["unify"]:
            reasons.append(f"统一版本/{kind_text}")
        else:
            reasons.append(kind_text)
    if p["swapped"] and not p["dead_fix"]:
        reasons.append("换源")
    return f"（{'＋'.join(reasons)}）" if reasons else ""


def print_cdn_plan(plan_data: dict, *, show_diff: bool = False, dry_run: bool = False) -> None:
    """打印变更计划摘要与可选逐文件预览。"""
    refs = plan_data["refs"]
    plan = plan_data["plan"]
    counts = plan_data["counts"]
    files_to_update = plan_data["files_to_update"]
    frozen = plan_data["frozen"]
    resolved = plan_data["resolved"]
    constraints = plan_data["constraints"]

    title = (
        "CDN exception fix summary"
        if plan_data["fix_only"]
        else "CDN version sync summary (multi-source)"
    )
    print(f"\n{title}")
    print("=" * len(title))
    print(f"扫描引用总数：{len(refs)}")
    if counts["upgrade"]:
        print(f"版本升级：{counts['upgrade']} 处")
    if counts["downgrade"]:
        print(f"版本降级：{counts['downgrade']} 处")
    if counts["pin"]:
        print(f"版本锁定：{counts['pin']} 处")
    if counts["change"]:
        print(f"其他版本变更：{counts['change']} 处")
    if counts["unify"]:
        print(f"其中统一跨源/跨文件版本：{counts['unify']} 处")
    print(f"换源（含死链修复/目标源缺失）：{counts['swap']} 处（其中死链修复 {counts['dead_fix']} 处）")
    if counts["non_policy"]:
        print(
            f"[提示] 其中 {counts['non_policy']} 处换源落在方案 B 默认白名单"
            "（jsdelivr / jsdelivr-fastly）之外，属于应急兜底，"
            "将触发 check_structure.py 的 cdn-source 警告（WARN）。"
        )
    print(f"无变化：{len(refs) - len(plan)} 处")
    print(f"涉及文件数：{len(files_to_update)}")
    for name in plan_data["libs_present"]:
        if name in frozen:
            print(f"  {name} -> 保持当前版本")
        else:
            c = constraints.get(name, "")
            c_note = ""
            if c == "fix-only":
                c_note = "（仅统一版本/修死链）"
            elif c == "explicit":
                c_note = "（指定版本）"
            elif c:
                c_note = f"（约束：{format_constraint(c)}）"
            print(f"  {name} -> {resolved[name]}{c_note}")

    if plan_data["unknown_blocked"]:
        print(
            f"\n[提示] 有 {plan_data['unknown_blocked']} 处目标引用因网络探测返回 [UNKNOWN] 而跳过；"
            "若处于受限网络且确认目标版本存在，可加 --no-probe 跳过可达性探测。"
        )

    if not plan:
        if plan_data["unknown_blocked"]:
            print("\n未生成可执行变更（受探测网络状态阻塞）。")
        else:
            reach = "且已探测可达" if plan_data["probe"] else "（未探测可达性）"
            print(f"\n所有目标引用已满足要求{reach}，无需变更。")
        return

    if show_diff:
        header = "\n[DRY RUN] 以下变更将被执行：" if dry_run else "\n待执行变更预览："
        print(header)
        by_file: dict[str, list[dict]] = defaultdict(list)
        for p in plan:
            by_file[p["ref"]["file"]].append(p)
        for f, items in sorted(by_file.items()):
            tag = " [骨架]" if is_scaffold_file(f) else ""
            print(f"\n  {f}{tag}:")
            for p in items:
                r = p["ref"]
                src_tag = (
                    f"{r['source']} → {p['new_source']}"
                    if p["swapped"]
                    else r["source"]
                )
                reason_s = _format_plan_reasons(p)
                print(f"    - [{src_tag}] L{r['line']} {r['match']}")
                print(f"        -> {p['new_url']}  {reason_s}")


def apply_cdn_plan(plan_data: dict) -> int:
    """将 `plan_cdn_changes()` 生成的变更计划精确写入文件。"""
    plan = plan_data["plan"]
    if not plan:
        return 0
    root: Path = plan_data["root"]
    files_to_update: dict[Path, list[dict]] = plan_data["files_to_update"]
    errors: list[str] = []

    for path, items in files_to_update.items():
        try:
            text = path.read_text(encoding="utf-8")
            # 按字符偏移倒序精确替换，避免误替换重复/前缀子串
            ordered = sorted(items, key=lambda p: p["ref"]["start"], reverse=True)
            last_start: int | None = None
            for p in ordered:
                r = p["ref"]
                start, end, old, new = r["start"], r["end"], r["match"], p["new_url"]
                if last_start is not None and end > last_start:
                    raise RuntimeError(f"检测到重叠匹配区间：{start}..{end}")
                if text[start:end] != old:
                    raise RuntimeError(f"文件内容已变化，第 {r['line']} 行匹配失效")
                text = text[:start] + new + text[end:]
                last_start = start
            path.write_text(text, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.relative_to(root).as_posix()}: {exc}")

    if errors:
        print("\n替换过程中发生错误：")
        for err in errors:
            print(f"  - {err}")
        return 1

    c = plan_data["counts"]
    parts = []
    if c["upgrade"]:
        parts.append(f"升级 {c['upgrade']}")
    if c["downgrade"]:
        parts.append(f"降级 {c['downgrade']}")
    if c["pin"]:
        parts.append(f"锁定 {c['pin']}")
    if c["change"]:
        parts.append(f"变更 {c['change']}")
    if c["swap"]:
        parts.append(f"换源 {c['swap']}（含死链修复 {c['dead_fix']}）")
    detail = "／".join(parts) if parts else f"共 {len(plan)}"
    print(
        f"\n结果：成功变更 {len(plan)} 处引用（{detail}），"
        f"涉及 {len(files_to_update)} 个文件"
    )
    return 0


def replace_cdn_references(
    root: Path | None = None,
    target_versions: dict[str, str] | None = None,
    dry_run: bool = False,
    probe: bool = True,
    on_missing: str = "swap",
    fix_dead: bool = True,
    *,
    libs: str | Iterable[str] | None = None,
    constraint_override: str | None = None,
    ignore_policy: bool = False,
    fix_only: bool = False,
    include_scaffold: bool = True,
) -> int:
    """按策略或指定版本同步仓库 CDN 引用；支持单库筛选、升降级与死链修复。"""
    try:
        plan_data = plan_cdn_changes(
            root=root,
            target_versions=target_versions,
            libs=libs,
            constraint_override=constraint_override,
            ignore_policy=ignore_policy,
            fix_only=fix_only,
            probe=probe,
            on_missing=on_missing,
            fix_dead=fix_dead,
            include_scaffold=include_scaffold,
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1

    if not plan_data["ok"]:
        return plan_data["exit_code"]
    if not plan_data["refs"]:
        return 0

    print_cdn_plan(plan_data, show_diff=dry_run, dry_run=dry_run)
    if dry_run or not plan_data["plan"]:
        return 0
    return apply_cdn_plan(plan_data)


# ---------------------------------------------------------------------------
# CLI 命令入口（保留 cmd_update_cdn_versions 签名向后兼容）
# ---------------------------------------------------------------------------


def cmd_update_cdn_versions(
    dry_run: bool = False,
    probe: bool = True,
    root: Path | None = None,
    on_missing: str = "swap",
    fix_dead: bool = True,
    *,
    libs: str | Iterable[str] | None = None,
    constraint_override: str | None = None,
    ignore_policy: bool = False,
    include_scaffold: bool = True,
) -> int:
    action = "CDN library sync (DRY RUN)" if dry_run else "CDN library sync"
    print(action)
    print("=" * len(action))
    return replace_cdn_references(
        root=root,
        dry_run=dry_run,
        probe=probe,
        on_missing=on_missing,
        fix_dead=fix_dead,
        libs=libs,
        constraint_override=constraint_override,
        ignore_policy=ignore_policy,
        include_scaffold=include_scaffold,
    )


def cmd_fix_cdn_references(
    *,
    dry_run: bool = False,
    probe: bool = True,
    root: Path | None = None,
    on_missing: str = "swap",
    libs: str | Iterable[str] | None = None,
    include_scaffold: bool = True,
) -> int:
    action = "CDN exception fix (DRY RUN)" if dry_run else "CDN exception fix"
    print(action)
    print("=" * len(action))
    return replace_cdn_references(
        root=root,
        dry_run=dry_run,
        probe=probe,
        on_missing=on_missing,
        fix_dead=True,
        fix_only=True,
        libs=libs,
        include_scaffold=include_scaffold,
    )


# ---------------------------------------------------------------------------
# 交互式子菜单（CDN 库管理）
# ---------------------------------------------------------------------------


def format_cdn_status_brief(root: Path | None = None) -> str:
    """返回纯本地扫描的单行 CDN 状态摘要（不联网）。"""
    root = root or ROOT
    policy = load_cdn_policy(root)
    local = summarize_local_versions(root)
    parts: list[str] = []
    for lib in LIB_DEFINITIONS:
        name = lib["name"]
        vers = local.get(name, [])
        constraint = format_constraint(policy[name]["constraint"])
        pin_suffix = f"[{constraint}]" if constraint != "latest" else ""
        if not vers:
            parts.append(f"{name}:未引用{pin_suffix}")
        elif len(vers) == 1:
            parts.append(f"{name}@{vers[0]}{pin_suffix}")
        else:
            joined = "/".join(vers)
            parts.append(f"{name}@不一致({joined}){pin_suffix}")
    return " / ".join(parts) if parts else "无"


def _preview_and_confirm_plan(
    root: Path,
    *,
    libs: list[str] | None = None,
    constraint_override: str | None = None,
    ignore_policy: bool = False,
    fix_only: bool = False,
    probe: bool = True,
) -> int:
    """先生成并展示预览，若存在变更再请用户确认写入；若因网络 UNKNOWN 阻塞则可选跳过探测。"""
    try:
        plan_data = plan_cdn_changes(
            root=root,
            libs=libs,
            constraint_override=constraint_override,
            ignore_policy=ignore_policy,
            fix_only=fix_only,
            probe=probe,
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1

    if not plan_data["ok"]:
        return plan_data["exit_code"]
    if not plan_data["refs"]:
        return 0

    print_cdn_plan(plan_data, show_diff=True, dry_run=False)

    if not plan_data["plan"] and probe and plan_data["unknown_blocked"]:
        if _ask_yes_no("是否跳过可达性探测（--no-probe）重新生成预览？", default=False):
            return _preview_and_confirm_plan(
                root,
                libs=libs,
                constraint_override=constraint_override,
                ignore_policy=ignore_policy,
                fix_only=fix_only,
                probe=False,
            )
        return 0

    if not plan_data["plan"]:
        return 0

    if _ask_yes_no("确认写入以上变更？", default=False):
        return apply_cdn_plan(plan_data)
    print("已取消，未修改任何文件。")
    return 0


def _interactive_check(root: Path, *, probe: bool) -> None:
    title = "检查 CDN 版本状态 + 可达性探测" if probe else "检查 CDN 版本状态"
    print(f"\n{title}")
    print("=" * len(title))
    try:
        report = inspect_cdn_versions(root=root, probe=probe)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return

    print_cdn_report(report, show_cli_hints=False)
    if report["all_failed"] or not report["libs_present"]:
        return

    # 全部符合策略且无异常时，不死板询问是否更新
    if not report["needs_action"]:
        if report["has_newer_major"]:
            newer = [
                f"{e['name']} ({e['npm_latest']})"
                for e in report["entries"]
                if e["newer_major_available"]
            ]
            print(
                f"提示：{', '.join(newer)} 另有更新大版本受当前策略限制；"
                "如需跨大版本切换，请使用“4. 管理单个库”。"
            )
        return

    if report["has_version_change"]:
        diffs = []
        for e in report["entries"]:
            if e["change_kinds"] and e["target_version"]:
                cur = "/".join(sorted(e["versions_seen"].keys()))
                diffs.append(f"{e['name']}: {cur} -> {e['target_version']}")
        print("可按当前策略同步的库：" + "；".join(diffs))
        if _ask_yes_no("是否立即预览同步变更？", default=False):
            _preview_and_confirm_plan(root, probe=True)
    elif report["has_inconsistent"] or report["has_dead"]:
        if _ask_yes_no("检测到版本不一致或 404 死链，是否立即预览修复方案？", default=False):
            _preview_and_confirm_plan(root, fix_only=True, probe=True)


def _interactive_single_lib(root: Path) -> None:
    try:
        policy = load_cdn_policy(root)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return
    local = summarize_local_versions(root)

    print("\n选择要管理的 CDN 库")
    print("-" * 20)
    for idx, lib in enumerate(LIB_DEFINITIONS, 1):
        name = lib["name"]
        vers = local.get(name, [])
        v_s = f"@{vers[0]}" if len(vers) == 1 else ("未引用" if not vers else "不一致")
        c_s = format_constraint(policy[name]["constraint"])
        print(f"{idx}. {name:<8}（本地 {v_s} | 策略 {c_s}）")
    print("0. 返回")
    try:
        raw = input("请选择库编号: ").strip()
    except EOFError:
        return
    if raw in ("", "0"):
        return
    if not raw.isdigit() or not (1 <= int(raw) <= len(LIB_DEFINITIONS)):
        print("无效编号。")
        return

    lib_def = LIB_DEFINITIONS[int(raw) - 1]
    name = lib_def["name"]
    pkg = lib_def["npm_package"]
    print(f"\n正在查询 {name} ({pkg}) 可用大版本...")
    info = fetch_npm_package_info(pkg)

    while True:
        policy = load_cdn_policy(root)
        pol = policy[name]
        local = summarize_local_versions(root)
        vers = local.get(name, [])
        local_s = ", ".join(f"@{v}" for v in vers) if vers else "未引用"

        print(f"\n管理单个库：{name} ({pkg})")
        print("-" * 32)
        print(f"本地引用版本：{local_s}")
        print(f"当前策略约束：{format_constraint(pol['constraint'])}")
        if pol["reason"]:
            print(f"策略备注：{pol['reason']}")
        if info:
            tgt = resolve_version_by_constraint(info, pol["constraint"])
            print(f"策略目标版本：{tgt or '无匹配稳定版'}（npm latest: {info['latest']}）")
            top_majors = info["majors"][:6]
            print("npm 可用大版本（各主版本最新稳定版）：")
            for m in top_majors:
                ver = info["by_major"][m]
                tag = "  [npm latest]" if ver == info["latest"] else ""
                print(f"  - {m}.x -> {ver}{tag}")
            if len(info["majors"]) > len(top_majors):
                print(f"  … 其余 {len(info['majors']) - len(top_majors)} 个更早大版本省略")
        else:
            print("npm 版本信息暂不可用（可先修改策略或稍后刷新缓存）。")

        print("\n1. 按当前策略同步该库（先预览后确认）")
        print("2. 修改该库大版本策略（可选立即同步）")
        print("3. 仅临时切换一次大版本（不改策略文件）")
        print("0. 返回上级菜单")
        try:
            sub = input("请选择操作编号: ").strip()
        except EOFError:
            return
        if sub in ("", "0"):
            return
        if sub == "1":
            if not vers:
                print("仓库中未找到该库的引用，无需同步。")
            else:
                _preview_and_confirm_plan(root, libs=[name], probe=True)
            _pause()
        elif sub == "2":
            print("约束格式示例：latest（跟随最新）、11（锁定 11.x）、<12（小于 12）、<=11")
            try:
                new_raw = input(
                    f"请输入新约束 [{pol['constraint']}]: "
                ).strip()
            except EOFError:
                return
            if not new_raw:
                print("未修改策略。")
                continue
            try:
                norm = normalize_constraint(new_raw)
            except ValueError as exc:
                print(f"[ERROR] {exc}")
                continue
            if info:
                preview_ver = resolve_version_by_constraint(info, norm)
                if preview_ver is None:
                    print(f"[WARN] npm 中未找到满足 {format_constraint(norm)} 的稳定版本。")
                    if not _ask_yes_no("仍要保存该策略吗？", default=False):
                        continue
                else:
                    print(f"该约束当前对应稳定版：@{preview_ver}")
            default_hint = pol["reason"] if norm == pol["constraint"] else ""
            prompt_hint = f" [{default_hint}]（输入 - 可清空）" if default_hint else "（回车留空）"
            try:
                reason_raw = input(f"原因备注{prompt_hint}: ").strip()
            except EOFError:
                return
            if reason_raw == "-":
                new_reason = ""
            elif reason_raw:
                new_reason = reason_raw
            else:
                new_reason = default_hint if norm == pol["constraint"] else ""
            policy[name] = {"constraint": norm, "reason": new_reason}
            save_cdn_policy(policy, root)
            print(f"已保存策略：{name} -> {format_constraint(norm)}")
            if vers and info:
                tgt_after = resolve_version_by_constraint(info, norm)
                need_sync = tgt_after is not None and any(v != tgt_after for v in vers)
                if need_sync and _ask_yes_no("是否立即按新策略预览并同步仓库引用？", default=True):
                    _preview_and_confirm_plan(root, libs=[name], probe=True)
            _pause()
        elif sub == "3":
            if not vers:
                print("仓库中未找到该库的引用。")
                _pause()
                continue
            print("约束格式示例：latest、11（或 11.x）、<12、<=11")
            try:
                tmp_raw = input("请输入本次临时约束（回车取消）: ").strip()
            except EOFError:
                return
            if not tmp_raw:
                continue
            try:
                norm = normalize_constraint(tmp_raw)
            except ValueError as exc:
                print(f"[ERROR] {exc}")
                continue
            _preview_and_confirm_plan(
                root, libs=[name], constraint_override=norm, probe=True
            )
            _pause()
        else:
            print("无效编号，请重试。")


def _interactive_edit_policy(root: Path) -> None:
    print()
    if cmd_show_cdn_policy(root) != 0:
        return
    if not _ask_yes_no("\n是否修改某个库的策略？", default=False):
        return
    print("可选库：" + "、".join(f"{i}={lib['name']}" for i, lib in enumerate(LIB_DEFINITIONS, 1)))
    try:
        raw_lib = input("请输入库编号或名称（回车取消）: ").strip()
    except EOFError:
        return
    if not raw_lib:
        return
    try:
        if raw_lib.isdigit() and 1 <= int(raw_lib) <= len(LIB_DEFINITIONS):
            name = LIB_DEFINITIONS[int(raw_lib) - 1]["name"]
        else:
            name = resolve_lib_name(raw_lib)
        policy = load_cdn_policy(root)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return
    cur = policy[name]
    try:
        raw_c = input(
            f"请输入 {name} 的新约束（latest / 11 / <12 / <=11）[{cur['constraint']}]: "
        ).strip()
    except EOFError:
        return
    if not raw_c:
        print("未修改。")
        return
    try:
        norm = normalize_constraint(raw_c)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return
    try:
        raw_r = input("原因备注（输入 - 可清空，回车默认清空旧备注或保持同约束备注）: ").strip()
    except EOFError:
        return
    if raw_r == "-":
        reason_arg: str | None = ""
    elif raw_r:
        reason_arg = raw_r
    else:
        reason_arg = None
    cmd_set_cdn_policy(name, norm, reason=reason_arg, root=root)


def run_cdn_menu(root: Path | None = None) -> int:
    """打开交互式 CDN 库管理子菜单。"""
    root = root or ROOT
    while True:
        print("\nCDN 库管理")
        print("=" * 16)
        try:
            policy = load_cdn_policy(root)
            local = summarize_local_versions(root)
            rel_pol = policy_path_for(root).relative_to(root).as_posix()
            print(f"当前策略摘要（{rel_pol}）：")
            for lib in LIB_DEFINITIONS:
                name = lib["name"]
                c_s = format_constraint(policy[name]["constraint"])
                vers = local.get(name, [])
                if not vers:
                    v_s = "未引用"
                elif len(vers) == 1:
                    v_s = f"@{vers[0]}"
                else:
                    v_s = "不一致：" + "/".join(vers)
                note = f"  # {policy[name]['reason']}" if policy[name]["reason"] else ""
                print(f"  - {name:<8}: 策略 {c_s:<7} | 本地 {v_s}{note}")
        except Exception as exc:  # noqa: BLE001
            print(f"策略摘要读取失败：{exc}")

        print("\n1. 检查版本状态（对照策略与 npm）")
        print("2. 检查版本状态 + 可达性探测（probe）")
        print("3. 按当前策略同步全部库（先预览后确认）")
        print("4. 管理单个库（查看大版本 / 切换版本 / 改策略）")
        print("5. 查看 / 修改大版本策略")
        print("6. 仅修复异常引用（跨源不一致 / 404 死链，不升级）")
        print("7. 刷新 npm 与探测缓存")
        print("0. 返回主菜单")

        try:
            choice = input("请选择操作编号: ").strip()
        except EOFError:
            return 0
        if choice == "":
            continue
        if choice == "0":
            return 0
        if choice == "1":
            _interactive_check(root, probe=False)
            _pause()
        elif choice == "2":
            _interactive_check(root, probe=True)
            _pause()
        elif choice == "3":
            _preview_and_confirm_plan(root, probe=True)
            _pause()
        elif choice == "4":
            _interactive_single_lib(root)
        elif choice == "5":
            _interactive_edit_policy(root)
            _pause()
        elif choice == "6":
            _preview_and_confirm_plan(root, fix_only=True, probe=True)
            _pause()
        elif choice == "7":
            clear_cdn_caches()
            print("已清空本次会话的 npm 版本与 URL 探测缓存。")
        else:
            print("无效编号，请重试。")
            _pause()
