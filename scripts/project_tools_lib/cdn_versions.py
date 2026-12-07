"""CDN 版本管理（多源增强版）：npm registry 查询、多 CDN 源扫描、跨源一致性
检查、URL 可达性探测、以及"保源保路径"的版本替换 + 死链自动修复。

相对旧版的增强：
1. 多源支持：jsdelivr（含 fastly / gcore 镜像域）、unpkg、staticfile、cdnjs，
   而不再只认 cdn.jsdelivr.net —— 多 CDN 容错链（fallback 数组）里的每一条
   都能被扫描、比对、同步升级。
2. 每库支持多产物（如 mermaid 的 UMD mermaid.min.js 与 ESM
   mermaid.esm.min.mjs 两种形态分别登记），产物路径按源类型自动翻译
   （npm 型用包内路径，staticfile/cdnjs 等扁平目录用文件名）。
3. 跨源版本一致性检查：同一库在不同 CDN 源必须同版本，否则报错——
   这是 fallback 链语义等价的前提，旧版完全看不见。
4. --probe 可达性探测：对每条引用发 Range 请求实测状态码，能抓出
   "源没收录该版本 / 路径形态写错"这类死链（例：staticfile 未收录
   mermaid 11.x；staticfile 为扁平路径、写 npm 的 dist/ 路径会 404）。
5. 未登记库发现：仓库里出现清单之外的外部 CDN 引用时列出提醒，
   避免新手册引入新库后扫描静默漏报。
6. 替换策略（update）：
   - 保源保路径：默认只把版本号换成目标版本，按每条引用各自的源与
     产物路径重建 URL，fallback 数组整体同步升级。
   - 目标版本在原源不存在时不再"一刀切阻止"，按 --on-missing 处置：
       swap（默认）自动换到能提供该版本的等价源（fastly/gcore 镜像优先），
                  各源仍保持同一版本；同文件已用的源不会被重复换入；
       skip        该库本次不升级（各引用保持当前版本），仅做死链修复；
       abort       旧版行为，直接阻止退出。
   - 死链自动修复（--no-fix-dead 关闭）：现存 404 引用按"同版本换等价源"
     修复（例：staticfile mermaid@11.17.2 → fastly 镜像同版本），升级与
     修复一次完成。
   - 替换前仅探测"实际会变更/需要修复"的目标 URL，无需改动的引用不再
     拖累整个库。

数据源：npm registry (https://registry.npmjs.org/)，仅使用 Python 标准库。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

try:  # 作为包模块使用（仓库内）
    from .common import ROOT
except ImportError:  # 独立运行（测试 / 临时扫描）
    from common import ROOT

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

# ---------------------------------------------------------------------------
# 库定义（每库登记若干"产物"；同一产物在每个源上的路径由源类型自动翻译：
# npm 型源用 npm_entry（包内路径），扁平型源用 flat_entry（文件名））
# ---------------------------------------------------------------------------

LIB_DEFINITIONS: list[dict] = [
    {
        "name": "ECharts",
        "npm_package": "echarts",
        "products": [
            {"key": "echarts.min.js",
             "npm_entry": "dist/echarts.min.js", "flat_entry": "echarts.min.js"},
        ],
    },
    {
        "name": "Mermaid",
        "npm_package": "mermaid",
        "products": [
            {"key": "mermaid.min.js",
             "npm_entry": "dist/mermaid.min.js", "flat_entry": "mermaid.min.js"},
            {"key": "mermaid.esm.min.mjs",
             "npm_entry": "dist/mermaid.esm.min.mjs", "flat_entry": "mermaid.esm.min.mjs"},
        ],
        # 实测备注（2026-09）：staticfile 对 mermaid 收录停在 10.9.x、
        # cdnjs 停在 11.15.0，新版本务必 --probe 后再定回退链成员。
    },
    {
        "name": "SVG.js",
        "npm_package": "@svgdotjs/svg.js",
        "products": [
            {"key": "svg.min.js",
             "npm_entry": "dist/svg.min.js", "flat_entry": "svg.min.js"},
        ],
    },
]


def entry_for_source(lib_def: dict, source: str, product_key: str) -> str | None:
    """产物在某源上的实际路径；该源不承载此产物时返回 None。"""
    product = next(
        (p for p in lib_def["products"] if p["key"] == product_key), None
    )
    if product is None:
        return None
    kind = CDN_SOURCES[source]["kind"]
    return product["npm_entry"] if kind == "npm" else product["flat_entry"]


# ---------------------------------------------------------------------------
# npm registry 查询
# ---------------------------------------------------------------------------

_NPM_REGISTRY = "https://registry.npmjs.org/"
_PROBE_UA = "Mozilla/5.0 (compatible; kbacg-cdn-tools/2.1)"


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
# 可达性探测（带缓存：同一条 URL 在一次运行中只探测一次）
# ---------------------------------------------------------------------------

_PROBE_CACHE: dict[str, tuple[str, str]] = {}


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
            # 末尾边界：避免把 xxx.min.js 匹配成 xxx.min.js.map 之类的前缀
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


def scan_cdn_references(root: Path) -> list[dict]:
    """扫描仓库中所有 HTML / JS 文件，返回全部 CDN 引用记录。

    每条记录格式：{
        "lib": "ECharts",            # 库名（"@unknown" = 未登记库）
        "source": "unpkg",           # CDN 源
        "product": "echarts.min.js", # 产物键（跨源路径翻译的依据）
        "entry": "dist/echarts.min.js",
        "file": "doc/xxx.html",
        "line": 42,
        "match": "https://...",
        "version": "5.6.0",          # "unpinned" 表示未锁定版本
    }
    """
    results: list[dict] = []
    target_files = sorted(
        {p for ext in ("*.html", "*.js") for p in root.rglob(ext)}
    )
    lib_pats = [(lib, *sp) for lib in LIB_DEFINITIONS for sp in _lib_patterns(lib)]

    for target_file in target_files:
        try:
            text = target_file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = str(target_file.relative_to(root))
        for lib_def, source, product_key, entry, pat in lib_pats:
            for m in pat.finditer(text):
                version = m.group(1) or "unpinned"
                line_num = text[: m.start()].count("\n") + 1
                results.append(
                    {
                        "lib": lib_def["name"],
                        "source": source,
                        "product": product_key,
                        "entry": entry,
                        "file": rel,
                        "line": line_num,
                        "match": m.group(0),
                        "version": version,
                    }
                )
        # 未登记库发现（只在 HTML/JS 的外链里找 npm 型 / flat 型引用）
        for m in (*_UNKNOWN_NPM_RE.finditer(text), *_UNKNOWN_FLAT_RE.finditer(text)):
            url = m.group(0)
            if any(r["match"] == url for r in results):
                continue
            source, entry, ver = _match_groups(m)
            line_num = text[: m.start()].count("\n") + 1
            results.append(
                {
                    "lib": "@unknown",
                    "source": source,
                    "product": entry,
                    "entry": entry,
                    "file": rel,
                    "line": line_num,
                    "match": url,
                    "version": ver or "unpinned",
                }
            )
    return results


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


def _match_groups(m: re.Match) -> tuple[str, str, str]:
    return m.group("src"), m.group("entry"), m.group("ver")


# ---------------------------------------------------------------------------
# URL 重建（保源保路径）
# ---------------------------------------------------------------------------


def build_url(lib_def: dict, source: str, entry: str, version: str) -> str:
    spec = CDN_SOURCES[source]
    return spec["template"].format(
        pkg=lib_def["npm_package"], ver=version, entry=entry
    )


# ---------------------------------------------------------------------------
# 检查
# ---------------------------------------------------------------------------


def cmd_check_cdn_versions(
    root: Path | None = None, probe: bool = False, strict: bool = False
) -> int:
    """查询 npm 最新版本，对比仓库中各源引用；可选逐条探测可达性。"""
    root = root or ROOT
    print("CDN version check (multi-source)")
    print("=" * 31)

    refs = scan_cdn_references(root)
    known = [r for r in refs if r["lib"] != "@unknown"]
    unknown = [r for r in refs if r["lib"] == "@unknown"]
    libs_present = sorted({r["lib"] for r in known})

    if not libs_present:
        print("\n未找到任何已登记的 CDN 引用。")
        return 0

    print("\n查询 npm 最新版本...")
    latest_map: dict[str, str] = {}
    for name in libs_present:
        lib_def = next(l for l in LIB_DEFINITIONS if l["name"] == name)
        print(f"  {name} ({lib_def['npm_package']})...", end=" ", flush=True)
        ver = _fetch_npm_latest(lib_def["npm_package"])
        if ver:
            latest_map[name] = ver
            print(ver)
        else:
            print("查询失败")
    if not latest_map:
        print("\n[ERROR] 所有库的版本查询均失败，请检查网络连接。")
        return 1

    print(f"\n仓库引用扫描结果（共 {len(known)} 处，覆盖 {len({r['source'] for r in known})} 个源）")
    print("-" * 56)

    has_error = False  # 一致性 / 死链（strict 时非零退出）
    has_update = False  # 落后 npm 最新

    for lib_def in LIB_DEFINITIONS:
        if lib_def["name"] not in libs_present:
            continue
        name = lib_def["name"]
        latest = latest_map.get(name, "?")
        lib_refs = [r for r in known if r["lib"] == name]
        print(f"\n  {name} (npm latest: {latest})")

        versions_seen: dict[str, set[str]] = {}
        for r in lib_refs:
            versions_seen.setdefault(r["version"], set()).add(
                f"{r['source']}:{r['entry']}"
            )
        consistent = len(versions_seen) == 1
        all_latest = all(v == latest for v in versions_seen)
        status = "OK" if (consistent and all_latest) else (
            "ERROR" if not consistent else "NEEDS UPDATE"
        )
        print(f"    状态：{status}" + ("" if consistent else "  <-- 跨源/跨文件版本不一致！"))
        if not consistent:
            has_error = True
        for ver, uses in sorted(versions_seen.items()):
            flags = []
            if ver != latest:
                if ver == "unpinned":
                    flags.append("未锁定版本")
                    has_error = True
                else:
                    flags.append("非最新")
                    has_update = True
            files = sorted({r["file"] for r in lib_refs if r["version"] == ver})
            print(f"    @{ver} : {len(uses)} 个引用位（{', '.join(sorted(uses))}）{('（' + '、'.join(flags) + '）') if flags else ''}")
            for f in files:
                print(f"      - {f}")

        if probe:
            print("    可达性探测：")
            seen_urls: dict[str, str] = {}
            for r in lib_refs:
                seen_urls.setdefault(r["match"], f"{r['file']}:{r['line']}")
            for url, where in sorted(seen_urls.items()):
                status_p, note = probe_url(url)
                mark = {"OK": "✓", "DEAD": "✗", "REDIR": "~", "UNKNOWN": "?"}[status_p]
                if status_p == "DEAD":
                    has_error = True
                print(f"      {mark} [{status_p}] {url}  ({where}){(' ' + note) if note else ''}")

    if unknown:
        print(f"\n  [提醒] 发现 {len(unknown)} 处未登记的外部 CDN 引用（新增库请扩充 LIB_DEFINITIONS）：")
        for r in sorted(unknown, key=lambda x: (x["match"], x["file"]))[:20]:
            print(f"      - {r['match']}  ({r['file']}:{r['line']})")
        if len(unknown) > 20:
            print(f"      … 其余 {len(unknown) - 20} 处省略")

    print()
    if has_error:
        print("结果：发现版本不一致或不可用引用" + ("（strict 模式将返回非零）" if strict else ""))
        if has_update:
            print("  且部分引用落后于 npm 最新版本。")
        print("  修复建议：python scripts/run_cdn_tools.py update --root <仓库> --dry-run")
        return 2 if strict else 0
    if has_update:
        print("结果：引用版本一致、可达，但落后于 npm 最新版本")
        print("  升级：python scripts/run_cdn_tools.py update --root <仓库> --dry-run")
        return 0
    print("结果：通过（各源版本一致、为最新、可达）")
    return 0


# ---------------------------------------------------------------------------
# 替换（保源保路径升级 + 死链同版本换源修复）
# ---------------------------------------------------------------------------


def replace_cdn_references(
    root: Path | None = None,
    target_versions: dict[str, str] | None = None,
    dry_run: bool = False,
    probe: bool = True,
    on_missing: str = "swap",
    fix_dead: bool = True,
) -> int:
    """把仓库中各源引用同步替换为指定版本；现存死链按同版本换等价源修复。

    Args:
        root: 仓库根目录。
        target_versions: {库名: 目标版本}；缺省则自动查询 npm 最新。
        dry_run: 仅输出变更预览。
        probe: 探测模式。True 时替换前仅对"会实际变更/需修复"的目标 URL
            探测；False 时不探测（也无法发现死链），按原源直接重建。
        on_missing: 目标版本在原源不存在时的处置——
            "swap"（默认）换到能提供该版本的等价源；
            "skip" 该库本次不升级（保持各引用当前版本），仅修复死链；
            "abort" 直接阻止退出（旧版行为）。
        fix_dead: 修复现存 404 引用（同版本换等价源）。默认开启。
    """
    if on_missing not in ("swap", "skip", "abort"):
        raise ValueError(f"on_missing 取值非法：{on_missing}")
    root = root or ROOT
    lib_map = {lib["name"]: lib for lib in LIB_DEFINITIONS}
    refs = [r for r in scan_cdn_references(root) if r["lib"] != "@unknown"]
    if not refs:
        print("未找到任何已登记的 CDN 引用。")
        return 0
    libs_present = sorted({r["lib"] for r in refs})

    # 解析目标版本（只为仓库里实际出现的库查询 npm）
    resolved: dict[str, str] = {}
    failed: list[str] = []
    for name in libs_present:
        if target_versions and name in target_versions:
            resolved[name] = target_versions[name]
            continue
        print(f"查询 {name} ({lib_map[name]['npm_package']}) 最新版本...")
        latest = _fetch_npm_latest(lib_map[name]["npm_package"])
        if latest:
            resolved[name] = latest
        else:
            failed.append(name)
    if failed:
        print(f"[ERROR] 无法获取以下库的最新版本：{', '.join(failed)}")
        return 1

    # 同文件同产物的既有源集合（换源时避免换出重复的回退项）
    file_sources: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for r in refs:
        file_sources[(r["file"], r["lib"], r["product"])].add(r["source"])

    # ---- 阶段 A：可用性探测（只针对"会变更的目标 URL"；死链在阶段 B 逐条发现）----
    if probe:
        print("\n替换前探测（各源 × 产物的目标版本可用性）...")
    lacking: set[str] = set()
    for name in libs_present:
        lib_def = lib_map[name]
        pairs = sorted({(r["source"], r["product"]) for r in refs if r["lib"] == name})
        for source, product_key in pairs:
            entry = entry_for_source(lib_def, source, product_key)
            target = build_url(lib_def, source, entry, resolved[name])
            if not probe:
                continue
            st, note = probe_url(target)
            mark = {"OK": "✓", "DEAD": "✗", "REDIR": "~", "UNKNOWN": "?"}[st]
            print(f"  {mark} {name} @{resolved[name]} {source}（{entry}）[{st}]{(' ' + note) if note else ''}")
            if st == "DEAD":
                lacking.add(name)

    if lacking and probe:
        print(f"\n目标版本在部分源不可用：{', '.join(sorted(lacking))}")
        if on_missing == "abort":
            print("[ABORT] 已按 --on-missing abort 阻止替换。")
            print("        可换版本 / 手动处理，或改用 --on-missing swap（换等价源）/ skip（本次不升级）。")
            return 1

    frozen: set[str] = set()
    if lacking and on_missing == "skip":
        frozen = lacking
        print(f"  [skip] 以下库本次不升级（保持各引用当前版本，仅修复死链）：{', '.join(sorted(frozen))}")

    # ---- 阶段 B：逐引用生成变更计划 ----
    plan: list[dict] = []
    for r in refs:
        lib_def = lib_map[r["lib"]]
        desired_ver = r["version"] if r["lib"] in frozen else resolved[r["lib"]]
        if desired_ver == "unpinned":
            continue  # 冻结且未锁定的引用保持原样
        same_source_url = build_url(lib_def, r["source"], r["entry"], desired_ver)
        need_bump = same_source_url != r["match"]

        dead_cur = False
        if probe:
            cur_st, _ = probe_url(r["match"])
            dead_cur = cur_st == "DEAD"
            if dead_cur:
                print(f"  ✗ 发现死链：{r['match']}  ({r['file']}:{r['line']})")
        if not need_bump and not (dead_cur and fix_dead):
            continue  # 已在目标版本且可达，无事可做

        # 候选源：原源优先，其后按 SWAP_PREFERENCE；跳过同文件已占用的其它源
        taken = file_sources[(r["file"], r["lib"], r["product"])]
        candidates = [r["source"]] + [s for s in SWAP_PREFERENCE if s != r["source"]]
        chosen = None
        for cand in candidates:
            if cand != r["source"] and cand in taken:
                continue
            cand_entry = entry_for_source(lib_def, cand, r["product"])
            if cand_entry is None:
                continue
            cand_url = build_url(lib_def, cand, cand_entry, desired_ver)
            if cand_url == r["match"]:
                continue  # 与原样相同（探测模式下意味着死链），必须换
            if not probe:
                chosen = (cand, cand_url)
                break
            st, _ = probe_url(cand_url)
            if st == "OK":
                chosen = (cand, cand_url)
                break
        if chosen is None:
            if dead_cur:
                print(f"  [WARN] 死链无法自动修复（无可用等价源），保持原样：{r['match']}")
            else:
                print(f"  [WARN] 目标 URL 无法确认可用，保持原样：{r['match']}")
            continue
        cand, cand_url = chosen
        if cand != r["source"] and cand not in POLICY_PREFERRED_SOURCES:
            print(
                f"  [WARN] 应急换源至「{cand}」（不在方案 B 默认白名单 jsdelivr / jsdelivr-fastly 内，"
                f"将触发 check_structure.py 的 cdn-source 警告）：{r['file']}:{r['line']} -> {cand_url}"
            )
        plan.append(
            {
                "ref": r,
                "new_url": cand_url,
                "new_source": cand,
                "bump": need_bump,
                "dead_fix": dead_cur,
                "swapped": cand != r["source"],
            }
        )

    # ---- 汇总 ----
    n_bump = sum(1 for p in plan if p["bump"] and not p["swapped"])
    n_swap = sum(1 for p in plan if p["swapped"])
    n_dead_fixed = sum(1 for p in plan if p["dead_fix"])
    n_non_policy = sum(
        1 for p in plan if p["swapped"] and p["new_source"] not in POLICY_PREFERRED_SOURCES
    )
    files_to_update: dict[Path, dict[str, str]] = defaultdict(dict)
    for p in plan:
        files_to_update[root / p["ref"]["file"]][p["ref"]["match"]] = p["new_url"]

    print("\nCDN version replacement summary (multi-source)")
    print("=" * 42)
    print(f"引用总数：{len(refs)}")
    print(f"版本升级：{n_bump} 处")
    print(f"换源（含死链修复/目标源缺失）：{n_swap} 处（其中死链修复 {n_dead_fixed} 处）")
    if n_non_policy:
        print(
            f"[提示] 其中 {n_non_policy} 处换源落在方案 B 默认白名单（jsdelivr / jsdelivr-fastly）之外，"
            "属于应急兜底，将触发 check_structure.py 的 cdn-source 警告（WARN）。"
        )
    print(f"无变化：{len(refs) - len(plan)} 处")
    print(f"涉及文件数：{len(files_to_update)}")
    for name in libs_present:
        ver = "保持当前版本" if name in frozen else resolved[name]
        print(f"  {name} -> {ver}")

    if not plan:
        print("\n所有引用已是目标版本且可达，无需变更。")
        return 0

    if dry_run:
        print("\n[DRY RUN] 以下变更将被执行：")
        by_file: dict[str, list[dict]] = defaultdict(list)
        for p in plan:
            by_file[p["ref"]["file"]].append(p)
        for f, items in sorted(by_file.items()):
            print(f"\n  {f}:")
            for p in items:
                r = p["ref"]
                tags = []
                if p["swapped"]:
                    tags.append(f"{r['source']} → {p['new_source']}")
                else:
                    tags.append(r["source"])
                reasons = []
                if p["dead_fix"]:
                    reasons.append("死链修复")
                if p["bump"] and not p["dead_fix"]:
                    reasons.append("升级")
                if p["bump"] and p["dead_fix"]:
                    reasons.append("升级")
                reason_s = f"（{'＋'.join(reasons)}）" if reasons else ""
                print(f"    - [{' '.join(tags)}] {r['match']}")
                print(f"        -> {p['new_url']}  {reason_s}")
        return 0

    errors: list[str] = []
    for path, repls in files_to_update.items():
        try:
            text = path.read_text(encoding="utf-8")
            for old, new in repls.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.relative_to(root)}: {exc}")
    if errors:
        print("\n替换过程中发生错误：")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"\n结果：成功变更 {len(plan)} 处引用（升级 {n_bump}／换源 {n_swap}，其中死链修复 {n_dead_fixed}），涉及 {len(files_to_update)} 个文件")
    return 0


# ---------------------------------------------------------------------------
# 命令入口（签名与旧版兼容：project_tools.py 菜单无参调用不受影响）
# ---------------------------------------------------------------------------


def cmd_update_cdn_versions(
    dry_run: bool = False,
    probe: bool = True,
    root: Path | None = None,
    on_missing: str = "swap",
    fix_dead: bool = True,
) -> int:
    action = "CDN version update (DRY RUN)" if dry_run else "CDN version update"
    print(f"{action}")
    print("=" * len(action))
    return replace_cdn_references(
        root=root, dry_run=dry_run, probe=probe,
        on_missing=on_missing, fix_dead=fix_dead,
    )
