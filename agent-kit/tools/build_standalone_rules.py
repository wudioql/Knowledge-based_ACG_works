#!/usr/bin/env python3
"""从唯一真源 `acgn-handbook-builder-skill/` 自动编译生成单文件规则包 `02-ACGN手册构建规则文件.md`。

架构设计：
  - 根治过去 `SKILL.md` + `references/*.md` 与 `02`/`03` 手工双写导致的高昂同步负担与口径漂移。
  - 支持两种模式：
      python3 agent-kit/tools/build_standalone_rules.py          # 生成/更新 02-ACGN手册构建规则文件.md
      python3 agent-kit/tools/build_standalone_rules.py --check  # 仅校验产物与真源是否严格同步（CI 用）
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = KIT_ROOT / "acgn-handbook-builder-skill"
REFS_DIR = SKILL_DIR / "references"
OUT_FILE = KIT_ROOT / "02-ACGN手册构建规则文件.md"

REF_ORDER = [
    ("附录 A · 接单、推断与注册表规范", "intake-and-commission.md"),
    ("附录 B · 知识模型与单元契约", "knowledge-models.md"),
    ("附录 C · 研究清单与信源分级", "research-and-sources.md"),
    ("附录 D · 前端工程与可访问性契约", "frontend-engineering.md"),
    ("附录 E · 视觉主题工厂与反同质化", "visual-theme-factory.md"),
    ("附录 F · 三态验证矩阵与回归纪律", "validation-playbook.md"),
    ("附录 G · 失败模式与一线修复速查", "failure-modes.md"),
]


def _strip_frontmatter(md: str) -> str:
    if md.startswith("---\n"):
        parts = md.split("\n---\n", 1)
        if len(parts) == 2:
            return parts[1].lstrip()
    return md.lstrip()


def _demote_headings(md: str, shift: int = 1) -> str:
    """将输入 Markdown 的标题统一降级（代码块内部除外），保持合并后的单文件层级清晰。"""
    out: list[str] = []
    in_fence = False
    for line in md.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence and line.startswith("#"):
            m = re.match(r"^(#{1,6})(\s+.*)$", line)
            if m:
                new_level = min(6, len(m.group(1)) + shift)
                out.append("#" * new_level + m.group(2))
                continue
        out.append(line)
    return "\n".join(out)


def build_markdown() -> str:
    skill_raw = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    skill_body = _strip_frontmatter(skill_raw)
    # 去掉第一行一级标题，改由总控头承载
    skill_body = re.sub(r"^#\s+[^\n]+\n+", "", skill_body, count=1)

    chunks: list[str] = [
        "<!-- AUTO-GENERATED FILE: DO NOT EDIT MANUALLY. -->",
        "<!-- 本文件由 `python3 agent-kit/tools/build_standalone_rules.py` 从 `acgn-handbook-builder-skill/` 唯一真源自动编译生成。 -->",
        "<!-- 如需修改规则，请直接编辑 `acgn-handbook-builder-skill/SKILL.md` 或 `references/*.md` 后重跑生成脚本。 -->",
        "",
        "# ACGN 手册构建规则文件（单文件自包含版）",
        "",
        "> **定位**：供不支持 Agent Skills 目录挂载的纯对话环境直接粘贴或作为上下文附件读取。",
        "> 若你的运行环境支持技能目录，请直接加载 `agent-kit/acgn-handbook-builder-skill/`（附带可执行的静态与浏览器验证套件及起步骨架）。",
        "> 本文件与 Skill 真源逐字同源，由 CI 自动校验零漂移。",
        "",
        "---",
        "",
        skill_body.rstrip(),
    ]

    for section_title, filename in REF_ORDER:
        ref_path = REFS_DIR / filename
        ref_text = ref_path.read_text(encoding="utf-8").strip()
        # 去掉子文档首行 H1，统一使用附录 H2 标题
        ref_text = re.sub(r"^#\s+[^\n]+\n+", "", ref_text, count=1)
        demoted = _demote_headings(ref_text, shift=1)
        chunks.extend(
            [
                "",
                "---",
                "",
                f"## {section_title}（源自 `references/{filename}`）",
                "",
                demoted.rstrip(),
            ]
        )

    chunks.append("")
    return "\n".join(chunks)


def main() -> int:
    ap = argparse.ArgumentParser(description="从 acgn-handbook-builder-skill 编译生成单文件规则 02")
    ap.add_argument("--check", action="store_true", help="仅检查 02 是否与 Skill 真源一致，不写盘")
    args = ap.parse_args()

    expected = build_markdown()
    if args.check:
        if not OUT_FILE.is_file():
            print(f"[FAIL] 缺少单文件规则产物：{OUT_FILE.name}", file=sys.stderr)
            return 1
        actual = OUT_FILE.read_text(encoding="utf-8")
        if actual != expected:
            print(
                f"[FAIL] {OUT_FILE.name} 与 `acgn-handbook-builder-skill/` 真源不同步。\n"
                f"请运行 `python3 agent-kit/tools/build_standalone_rules.py` 重新生成。",
                file=sys.stderr,
            )
            return 1
        print(f"Standalone rules sync check: OK ({OUT_FILE.name} matches SKILL.md + references/)")
        return 0

    changed = not OUT_FILE.is_file() or OUT_FILE.read_text(encoding="utf-8") != expected
    if changed:
        OUT_FILE.write_text(expected, encoding="utf-8")
        print(f"Generated {OUT_FILE.relative_to(KIT_ROOT.parent)} ({len(expected.splitlines())} lines)")
    else:
        print(f"Up to date: {OUT_FILE.relative_to(KIT_ROOT.parent)} ({len(expected.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
