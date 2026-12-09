"""极简 CDN 锁版检查与同步模块（方案 B 专用）。

只管仓库实际使用的三个外部 JS 库（ECharts / Mermaid / SVG.js）在 jsdelivr（含 fastly 同构镜像）
上的三位语义化版本锁定与一致性，按 `_data/cdn-policy.json` 大版本约束从 npm registry 解析目标版本。
零第三方依赖，仅用 Python 标准库。
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

from .common import CDN_POLICY_PATH, DOCS_ROOT, ROOT, save_json, write_if_changed

SCAFFOLD_SCRIPT = (
    ROOT / "agent-kit" / "acgn-handbook-builder-skill" / "assets" / "scaffold" / "_shared" / "script.js"
)

LIBS = {
    "ECharts": {"pkg": "echarts", "entry": "dist/echarts.min.js"},
    "Mermaid": {"pkg": "mermaid", "entry": "dist/mermaid.esm.min.mjs"},
    "SVG.js": {"pkg": "@svgdotjs/svg.js", "entry": "dist/svg.min.js"},
}

PKG_TO_LIB = {v["pkg"]: k for k, v in LIBS.items()}

JSDELIVR_RE = re.compile(
    r"https://(?P<host>cdn|fastly)\.jsdelivr\.net/npm/"
    r"(?P<pkg>echarts|mermaid|@svgdotjs/svg\.js)@(?P<ver>[^/\"'\s]+)/(?P<entry>[^\"'\s]+)"
)
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def _target_files(include_scaffold: bool = True) -> list[Path]:
    files = sorted(DOCS_ROOT.glob("*/_shared/script.js")) if DOCS_ROOT.exists() else []
    if include_scaffold and SCAFFOLD_SCRIPT.is_file():
        files.append(SCAFFOLD_SCRIPT)
    return files


def load_policy() -> dict[str, dict[str, str]]:
    if not CDN_POLICY_PATH.is_file():
        return {name: {"constraint": "latest", "reason": ""} for name in LIBS}
    raw = json.loads(CDN_POLICY_PATH.read_text(encoding="utf-8"))
    return {
        name: {
            "constraint": str((raw.get(name) or {}).get("constraint") or "latest").strip(),
            "reason": str((raw.get(name) or {}).get("reason") or "").strip(),
        }
        for name in LIBS
    }


def _match_constraint(ver: str, constraint: str) -> bool:
    m = SEMVER_RE.match(ver)
    if not m:
        return False
    major = int(m.group(1))
    c = (constraint or "latest").strip().lower()
    if c in ("latest", "*"):
        return True
    if c.endswith(".x"):
        c = c[:-2]
    if c.isdigit():
        return major == int(c)
    if c.startswith("<="):
        return major <= int(c[2:].strip())
    if c.startswith("<"):
        return major < int(c[1:].strip())
    return ver == constraint.strip()


def _fetch_npm_versions(pkg: str) -> list[str]:
    url = f"https://registry.npmjs.org/{pkg}"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.npm.install-v1+json"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    versions = [v for v in (data.get("versions") or {}).keys() if SEMVER_RE.match(v)]
    versions.sort(key=lambda s: tuple(int(x) for x in s.split(".")))
    return versions


def resolve_target_version(lib_name: str, constraint: str) -> tuple[str | None, str | None]:
    """返回 (满足约束的最新稳定版, 全量最新稳定版)；网络不可用时返回 (None, None)。"""
    try:
        versions = _fetch_npm_versions(LIBS[lib_name]["pkg"])
    except Exception:
        return None, None
    if not versions:
        return None, None
    latest_all = versions[-1]
    matched = [v for v in versions if _match_constraint(v, constraint)]
    return (matched[-1] if matched else None), latest_all


def scan_local_refs(include_scaffold: bool = True) -> dict[str, list[dict]]:
    """扫描本地 `_shared/script.js` 中的 jsdelivr 引用。"""
    found: dict[str, list[dict]] = {name: [] for name in LIBS}
    for path in _target_files(include_scaffold):
        text = path.read_text(encoding="utf-8")
        rel = str(path.relative_to(ROOT))
        for m in JSDELIVR_RE.finditer(text):
            lib_name = PKG_TO_LIB[m.group("pkg")]
            found[lib_name].append(
                {
                    "file": rel,
                    "path": path,
                    "host": m.group("host"),
                    "ver": m.group("ver"),
                    "entry": m.group("entry"),
                    "url": m.group(0),
                }
            )
    return found


def cmd_check_cdn(
    *, lib_filter: str | None = None, offline: bool = False, include_scaffold: bool = True
) -> int:
    policy = load_policy()
    refs = scan_local_refs(include_scaffold)
    errors: list[str] = []
    notes: list[str] = []

    print("CDN library version check")
    print("=" * 25)
    for name, meta in LIBS.items():
        if lib_filter and name.lower() != lib_filter.lower() and meta["pkg"] != lib_filter.lower():
            continue
        items = refs[name]
        local_vers = sorted({it["ver"] for it in items})
        constraint = policy[name]["constraint"]
        unpinned = [v for v in local_vers if not SEMVER_RE.match(v)]
        if unpinned:
            errors.append(f"{name}: 存在未锁死三位小版本的引用 {unpinned}")
        if len(local_vers) > 1:
            errors.append(f"{name}: 跨文件/跨镜像版本不一致 {local_vers}")

        target, latest_all = (None, None) if offline else resolve_target_version(name, constraint)
        cur_str = ", ".join(local_vers) if local_vers else "未使用"
        if offline or target is None:
            status = "离线校验通过" if len(local_vers) <= 1 and not unpinned else "异常"
            print(f"  - {name:<8} 本地: {cur_str:<10} 策略: {constraint:<8} ({status})")
        else:
            outdated = bool(local_vers and local_vers != [target])
            tag = f"可同步 → {target}" if outdated else "已是策略最新"
            if latest_all and latest_all != target:
                tag += f"（npm 最新 {latest_all}，受策略 {constraint} 约束）"
            print(f"  - {name:<8} 本地: {cur_str:<10} 目标: {target:<10} [{tag}]")
            if outdated:
                notes.append(f"{name}: 本地 {cur_str} != 策略目标 {target}")

    if errors:
        for e in errors:
            print(f"  ✗ {e}")
        return 1
    if notes:
        print("\n提示：运行 `python3 scripts/project_tools.py cdn sync` 可一键同步到策略目标版本。")
    else:
        print("\n结果：通过（全部锁定且跨文件一致）")
    return 0


def cmd_sync_cdn(
    *,
    lib_filter: str | None = None,
    constraint_override: str | None = None,
    dry_run: bool = False,
    include_scaffold: bool = True,
) -> int:
    policy = load_policy()
    targets: dict[str, str] = {}
    for name, meta in LIBS.items():
        if lib_filter and name.lower() != lib_filter.lower() and meta["pkg"] != lib_filter.lower():
            continue
        c = constraint_override or policy[name]["constraint"]
        target, _ = resolve_target_version(name, c)
        if not target:
            print(f"[ERROR] 无法从 npm 解析 {name} 满足约束 `{c}` 的稳定版本。")
            return 1
        targets[name] = target

    changed_files = 0
    replacements = 0
    for path in _target_files(include_scaffold):
        orig = path.read_text(encoding="utf-8")

        def _repl(m: re.Match) -> str:
            nonlocal replacements
            lib_name = PKG_TO_LIB[m.group("pkg")]
            if lib_name not in targets or m.group("ver") == targets[lib_name]:
                return m.group(0)
            replacements += 1
            return (
                f"https://{m.group('host')}.jsdelivr.net/npm/"
                f"{m.group('pkg')}@{targets[lib_name]}/{m.group('entry')}"
            )

        updated = JSDELIVR_RE.sub(_repl, orig)
        if updated != orig:
            changed_files += 1
            rel = path.relative_to(ROOT)
            if dry_run:
                print(f"  [DRY-RUN] 将更新 {rel}")
            elif write_if_changed(path, updated):
                print(f"  ✓ 已更新 {rel}")

    mode = "预览" if dry_run else "同步"
    print(f"\nCDN {mode}完成：涉及 {changed_files} 个文件，{replacements} 处 URL。")
    return 0


def cmd_policy_cdn(lib_name: str | None = None, constraint: str | None = None, reason: str = "") -> int:
    policy = load_policy()
    if not lib_name:
        for k, v in policy.items():
            note = f"  # {v['reason']}" if v["reason"] else ""
            print(f"  {k:<8}: {v['constraint']}{note}")
        return 0
    matched = next((k for k in LIBS if k.lower() == lib_name.lower()), None)
    if not matched:
        print(f"[ERROR] 未知库名：{lib_name}（可选：{', '.join(LIBS)}）")
        return 1
    policy[matched] = {"constraint": constraint or "latest", "reason": reason}
    save_json(CDN_POLICY_PATH, policy)
    print(f"已更新 {matched} 策略为 `{policy[matched]['constraint']}`")
    return 0
