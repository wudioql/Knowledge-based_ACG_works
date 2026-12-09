#!/usr/bin/env python3
"""架构契约与文档一致性自检（零第三方依赖）。

第一性原理重构后，文字规则以 `acgn-handbook-builder-skill/` 为唯一真源（由 `build_standalone_rules.py`
单向编译 `02`），不再靠 70 条脆弱文本正则去修补多份手工双写文档。
本脚本专注于校验 **跨边界的硬契约（Structural Contracts）**：

  1. 单文件规则产物同步：`02-ACGN手册构建规则文件.md` == `build_standalone_rules.py` 实时输出
  2. Skill 物理自足性：`acgn-handbook-builder-skill/` 内不含任何越出本目录的 `../../tools` 引用，且引用的脚本 100% 存在
  3. 验证编排契约：`verify_all.sh` 的 `run_static` 数量与 `scripts/check_*.py` 完全对齐
  4. 委托 YAML Schema 对齐：`01-ACGN手册构建委托模板.md` §3 与 `references/intake-and-commission.md` §1.3 键集逐字相等
  5. 骨架开关契约：起步骨架 `style.css` 的 `data-nav` / `data-outline` 枚举与文档完全对齐
  6. 右下角保留区几何契约：文档中写出的保留区像素派生区间与 `_shared/home-button.css` 的 `--reserved-*` 真源严格相等
  7. 全库实测状态表契约：`04-架构演进与工程决策录.md` 受管区块与 `corpus_status.py` 实时结果一致
  8. 交付红灯扫描：`SKILL.md`、`README.md` 与 `references/*.md` 零运行时绑定措辞、零软化措辞
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TOOLS_DIR.parent
SITE_ROOT = KIT_ROOT.parent
SKILL_DIR = KIT_ROOT / "acgn-handbook-builder-skill"
SCRIPTS_DIR = SKILL_DIR / "scripts"
REFS_DIR = SKILL_DIR / "references"
SCAFFOLD_CSS = SKILL_DIR / "assets" / "scaffold" / "_shared" / "style.css"

RUNTIME_BIND_RE = re.compile(
    r"(在 Claude Cod[e]|Claude Code ski[l]l|Claude Code 用[户]|Cursor onl[y]|Codex 中|\.claude/skills/[a-z]|/plugin instal[l]\b)"
)
SOFT_WORD_RE = re.compile(r"(视情况而定|灵活把握|酌情|可以考[虑]|尽量保证|适[时]待)")


def extract_yaml_paths(md_text: str) -> set[str]:
    m = re.search(r"```yaml\n(.*?)```", md_text, re.S)
    if not m:
        return set()
    lines = []
    for raw in m.group(1).splitlines():
        ln = raw.split("  #")[0].rstrip()
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        lines.append((len(ln) - len(ln.lstrip()), ln.strip()))

    paths: set[str] = set()
    stack: list[tuple[int, str]] = []

    def path_of(key: str) -> str:
        return ".".join([k for _, k in stack] + [key])

    for indent, stripped in lines:
        while stack and stack[-1][0] >= indent:
            stack.pop()
        target = stripped[2:].strip() if stripped.startswith("- ") else stripped
        mm = re.match(r"^([a-z_][a-z0-9_]*)\s*:(.*)$", target)
        if not mm:
            continue
        paths.add(path_of(mm.group(1)))
        if not mm.group(2).strip():
            stack.append((indent, mm.group(1)))
    return paths


def parse_home_button_bands(css_path: Path) -> set[tuple[int, int]]:
    text = css_path.read_text(encoding="utf-8")
    vals = {
        m.group(1): m.group(2).strip()
        for m in re.finditer(r"(--reserved-[\w-]+)\s*:\s*([^;}]+)", text)
    }

    def _px(v: str) -> float | None:
        m = re.fullmatch(r"([0-9.]+)(px|rem|em)", v)
        if not m:
            return None
        return float(m.group(1)) * (16.0 if m.group(2) in ("rem", "em") else 1.0)

    ranges: set[tuple[int, int]] = set()
    for sfx in ("", "-mobile"):
        b = _px(vals.get("--reserved-bottom" + sfx, ""))
        r = _px(vals.get("--reserved-right" + sfx, ""))
        z = _px(vals.get("--reserved-size" + sfx, ""))
        if None not in (b, r, z):
            ranges.add((round(b), round(b + z)))
            ranges.add((round(r), round(r + z)))
    return ranges


def main() -> int:
    oks: list[str] = []
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        msg = f"{name}" + (f" ({detail})" if detail else "")
        (oks if ok else fails).append(msg)

    # 1. 02 单文件规则与 Skill SSOT 同步
    rc_sync = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "build_standalone_rules.py"), "--check"],
        capture_output=True,
        text=True,
    )
    check(
        "02 单文件规则与 Skill 真源完全同步",
        rc_sync.returncode == 0,
        rc_sync.stderr.strip() or "OK",
    )

    # 2. Skill 自足性与脚本引用真实存在
    skill_docs = [SKILL_DIR / "SKILL.md", SKILL_DIR / "README.md", *sorted(REFS_DIR.glob("*.md"))]
    reverse_refs: list[str] = []
    missing_scripts: list[str] = []
    existing_scripts = {p.name for p in SCRIPTS_DIR.iterdir() if p.is_file()}

    for doc in skill_docs:
        txt = doc.read_text(encoding="utf-8")
        if "../../tools/" in txt or "agent-kit/tools/check_" in txt:
            reverse_refs.append(doc.name)
        for m in re.finditer(r"\bscripts/([A-Za-z0-9_.-]+\.(?:py|mjs|sh))\b", txt):
            sname = m.group(1)
            if sname == "project_tools.py":
                continue  # 站点根级 CLI，非 skill 内置脚本
            if sname not in existing_scripts:
                missing_scripts.append(f"{doc.name} -> scripts/{sname}")

    check("Skill 文档无外层 tools/ 反向依赖", not reverse_refs, ", ".join(reverse_refs))
    check("Skill 文档引用的 scripts/* 全部存在", not missing_scripts, ", ".join(sorted(set(missing_scripts))))

    # 3. verify_all.sh 静态脚本编排对齐
    va_text = (SCRIPTS_DIR / "verify_all.sh").read_text(encoding="utf-8")
    run_static_n = len(re.findall(r"^run_static\s+", va_text, re.M))
    py_scripts = sorted(p.name for p in SCRIPTS_DIR.glob("check_*.py"))
    check(
        "verify_all.sh 覆盖全部 check_*.py 静态脚本",
        run_static_n == len(py_scripts) == 5,
        f"run_static={run_static_n}, check_*.py={len(py_scripts)} ({', '.join(py_scripts)})",
    )

    # 4. 委托模板 YAML Schema 键集一致
    yaml_01 = extract_yaml_paths((KIT_ROOT / "01-ACGN手册构建委托模板.md").read_text(encoding="utf-8"))
    yaml_ref = extract_yaml_paths((REFS_DIR / "intake-and-commission.md").read_text(encoding="utf-8"))
    diff_01 = sorted(yaml_01 - yaml_ref)
    diff_ref = sorted(yaml_ref - yaml_01)
    check(
        "委托 YAML Schema 键集一致 (01 ↔ intake-and-commission.md)",
        bool(yaml_01) and yaml_01 == yaml_ref,
        f"共 {len(yaml_01)} 键" if yaml_01 == yaml_ref else f"仅01={diff_01}, 仅ref={diff_ref}",
    )

    # 5. 骨架开关枚举对齐
    css_text = SCAFFOLD_CSS.read_text(encoding="utf-8")
    nav_vals = sorted(set(re.findall(r'\[data-nav="([a-z]+)"\]', css_text)))
    outline_vals = sorted(set(re.findall(r'\[data-outline="([a-z]+)"\]', css_text)))
    check(
        "起步骨架版式开关齐全",
        nav_vals == ["inline", "left", "right", "top"]
        and outline_vals == ["details", "drawer", "scroll", "static", "sticky"],
        f"nav={nav_vals}, outline={outline_vals}",
    )

    # 6. 工作台模板齐全
    wb_dir = SKILL_DIR / "assets" / "workbench"
    required_wb = {
        "00-recon-notes.md",
        "01-plan-checklist.md",
        "02-validation-report.md",
        "blocked.md",
        "progress.md",
        "source-register.md",
    }
    actual_wb = {p.name for p in wb_dir.glob("*.md")}
    check("工作台六份标准模板齐全", required_wb.issubset(actual_wb), f"{len(actual_wb)} 个文件")

    # 7. 右下角保留区派生区间与 _shared/home-button.css 真源一致
    hb_css = SITE_ROOT / "_shared" / "home-button.css"
    if hb_css.is_file():
        valid_ranges = parse_home_button_bands(hb_css)
        drift_hits: list[str] = []
        for doc in [SKILL_DIR / "SKILL.md", REFS_DIR / "failure-modes.md", REFS_DIR / "frontend-engineering.md"]:
            lines = doc.read_text(encoding="utf-8").splitlines()
            for idx, ln in enumerate(lines, 1):
                ctx = "\n".join(lines[max(0, idx - 2) : idx + 1])
                if not re.search(r"--reserved|返回主页按钮|右下角保留区", ctx):
                    continue
                for m in re.finditer(r"(\d+)\s*[–\-~至]\s*(\d+)\s*px", ln):
                    pair = (int(m.group(1)), int(m.group(2)))
                    if pair not in valid_ranges:
                        drift_hits.append(f"{doc.name}:{idx} ({pair[0]}–{pair[1]}px)")
        check(
            "文档中的保留区像素区间与 _shared/home-button.css 真源一致",
            not drift_hits,
            ", ".join(drift_hits) if drift_hits else f"真源区间 {sorted(valid_ranges)}",
        )

    # 8. 04 受管实测状态表与实时运行一致
    doc_04 = KIT_ROOT / "04-架构演进与工程决策录.md"
    if doc_04.is_file() and (SITE_ROOT / "doc").is_dir():
        import corpus_status  # type: ignore

        text_04 = doc_04.read_text(encoding="utf-8")
        m_block = re.search(
            r"<!-- BEGIN:corpus-status[^>]*-->\n(.*?)\n<!-- END:corpus-status -->",
            text_04,
            re.S,
        )
        live_table = corpus_status.render(corpus_status.collect(engines=False))
        check(
            "04-架构演进与工程决策录.md 全库状态受管区块与实跑一致",
            bool(m_block) and m_block.group(1).strip() == live_table.strip(),
            "如需刷新请运行 python3 agent-kit/tools/corpus_status.py --write"
            if not (m_block and m_block.group(1).strip() == live_table.strip())
            else "8 本 0 FAIL 同步",
        )

    # 9. 运行时中立与软化措辞红灯扫描
    bind_hits: list[str] = []
    soft_hits: list[str] = []
    for doc in skill_docs:
        for idx, ln in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            if "grep -rnE" in ln or "scan-ok" in ln:
                continue
            if RUNTIME_BIND_RE.search(ln):
                bind_hits.append(f"{doc.name}:{idx}")
            if SOFT_WORD_RE.search(ln):
                soft_hits.append(f"{doc.name}:{idx}")
    check("Skill 文档零运行时绑定措辞", not bind_hits, ", ".join(bind_hits))
    check("Skill 文档零软化模糊措辞", not soft_hits, ", ".join(soft_hits))

    # 10. AGENTS.md 行数纪律（保持精简路由定位）
    agents_md = SITE_ROOT / "AGENTS.md"
    if agents_md.is_file():
        n_lines = len(agents_md.read_text(encoding="utf-8").splitlines())
        check("AGENTS.md 保持精简路由（≤120 行）", n_lines <= 120, f"{n_lines} 行")

    print("=" * 68)
    print(f"架构契约与文档一致性检查：PASS {len(oks)} · FAIL {len(fails)}")
    print("=" * 68)
    for item in oks:
        print(f"  ✓ {item}")
    for item in fails:
        print(f"  ✗ {item}")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
