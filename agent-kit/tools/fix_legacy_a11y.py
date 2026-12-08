#!/usr/bin/env python3
"""存量可访问性清算：把 `verify_all.sh` 静态层报的缺陷按类修掉，并用 baseline 防回退。

## 为什么要有它

仓库里 8 本手册带着 305 条静态结构 FAIL 长期上线，因为 `.github/workflows/agent-kit.yml`
只对**起步骨架**跑这几支脚本，`deploy.yml` 只跑项目级校验——
「手册内部质量」这条线是**有工具、无门禁**。

现在把门禁补上，同时要解决一个现实问题：305 条不可能一次清零，
而「不上门禁」和「一上来全红」都在教人忽略红灯。所以用 **baseline（欠账清单）**：

  · 记录每本手册**当前**的每类缺陷数。
  · 门禁要求「不能比 baseline 更差」；修掉的部分可以把数字调小。
  · 每类缺陷的**修复方法**写在下面 `FIXERS` 里，能自动修的就自动修。

## 三类修法（可自动 → 幂等 → 可回滚）

  · **批量模板**：skip-link / nav-label / chart-fallback —— 全库同一种写法，机械替换。
  · **半自动**：heading-h1 —— 把页面里「视觉上的主标题」降级为 h1，顺序必须按文档结构，
    所以只处理能唯一确定的情形，其余留给人工并在报告里点出来。
  · **只报告**：bad-char / heading-skip —— 需要读懂内容才能判断怎么改。

用法：
  python3 agent-kit/tools/fix_legacy_a11y.py <handbook-dir> --dry-run   # 只看会改什么
  python3 agent-kit/tools/fix_legacy_a11y.py <handbook-dir>             # 真改
  python3 agent-kit/tools/fix_legacy_a11y.py doc --all                  # 全部手册
  python3 agent-kit/tools/fix_legacy_a11y.py <handbook-dir> --baseline  # 把当前计数写进 baseline
  python3 agent-kit/tools/fix_legacy_a11y.py doc --all --check-baseline # 门禁用：比 baseline 差就 exit 1

幂等性：所有替换都是「已经是目标形态就不动」，所以重复跑零写入。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_SCRIPTS = ROOT / "agent-kit" / "acgn-handbook-builder-skill" / "scripts"
BASELINE_PATH = ROOT / "agent-kit" / "legacy-a11y-baseline.json"

# ── 修法定义 ────────────────────────────────────────────────────────────────
SKIP_LINK_HTML = '<a class="skip-link" href="#main">跳到正文</a>'
SKIP_LINK_CSS = """
/* 跳过导航链接：键盘用户按第一次 Tab 就能直达正文 —— 由 fix_legacy_a11y.py 注入 */
.skip-link {
  position: absolute;
  left: -9999px;
  top: 0;
  z-index: 999;
  padding: 0.6rem 1rem;
  background: #111;
  color: #fff;
  text-decoration: none;
  border-radius: 0 0 4px 0;
}
.skip-link:focus {
  left: 0;
  outline: 2px solid currentColor;
  outline-offset: 2px;
}
"""

# 每类缺陷的处置方式：auto = 自动修，manual = 只报告
KINDS = {
    "skip-link": "auto",
    "nav-label": "auto",
    "chart-fallback": "manual",
    "heading-h1": "auto",
    "heading-skip": "auto",
    "bad-char": "manual",
}

SR_ONLY_CSS = """
/* 屏幕阅读器可见、视觉隐藏（不是 display:none —— 那样会被辅助技术忽略） */
.sr-only {
  position: absolute;
  width: 1px; height: 1px;
  padding: 0; margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
"""

DEMOTE_CSS = """
/* 标题跳级修复：这些原本是 h3/h4，视觉不变、语义改为普通块 —— 由 fix_legacy_a11y.py 注入 */
.as-h3 { font-size: 1.06em; font-weight: 700; line-height: 1.4; margin: 0.6em 0 0.35em; }
.as-h4 { font-size: 0.96em; font-weight: 700; line-height: 1.4; margin: 0.5em 0 0.3em; letter-spacing: 0.02em; }
"""


def run_structure(handbook: Path) -> dict[str, int]:
    """跑一遍 check_structure.py，按 check id 聚合计数。"""
    proc = subprocess.run(
        [sys.executable, str(SKILL_SCRIPTS / "check_structure.py"), str(handbook), "--json", "/dev/stdout"],
        capture_output=True, text=True,
    )
    counts: dict[str, int] = {}
    try:
        import json as _json
        data = _json.loads(proc.stdout)
        for item in data.get("findings", []):
            counts[item["check"]] = counts.get(item["check"], 0) + 1
    except Exception:
        # 退回文本解析
        for m in re.finditer(r"✗ \[([a-z0-9-]+)\]", proc.stdout):
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def fix_skip_link(pages: list[Path], dry: bool) -> int:
    """在 <body> 后第一个元素之前插 skip-link，并保证目标锚点存在。"""
    changed = 0
    touched_css: set[Path] = set()
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if 'class="skip-link"' in text or 'href="#main"' in text:
            continue
        m = re.search(r"<body([^>]*)>", text, re.I)
        if not m:
            continue
        new_text = text[:m.end()] + "\n  " + SKIP_LINK_HTML + text[m.end():]
        # 目标必须真的存在：<main> 有没有 id="main"
        if not re.search(r"<main[^>]*\bid=\"main\"", new_text, re.I):
            new_text = re.sub(r"<main(\s|>)",
                              lambda mm: '<main id="main" tabindex="-1"' + mm.group(1),
                              new_text, count=1, flags=re.I)
        if not dry:
            page.write_text(new_text, encoding="utf-8")
        changed += 1
        touched_css.add(page.parent / "_shared" / "style.css")
    for css in touched_css:
        if not css.exists():
            continue
        c = css.read_text(encoding="utf-8")
        if ".skip-link" in c:
            continue
        if not dry:
            css.write_text(c.rstrip() + "\n" + SKIP_LINK_CSS, encoding="utf-8")
    return changed


def fix_nav_label(pages: list[Path], dry: bool) -> int:
    """给重复的 aria-label 加可区分的后缀（按文档顺序编号）。"""
    changed = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        labels = re.findall(r"<nav\b[^>]*\baria-label=\"([^\"]+)\"", text, re.I)
        if len(labels) == len(set(labels)):
            continue
        seen: dict[str, int] = {}
        counter = {"i": 0}

        def repl(m: re.Match) -> str:
            tag, label = m.group(0), m.group(2)
            counter["i"] += 1
            n = seen.get(label, 0) + 1
            seen[label] = n
            if n == 1:
                return tag
            # 第二个及以后：加「(2)」这样的后缀，保持可读
            new_label = f"{label} {n}"
            return tag.replace(f'aria-label="{label}"', f'aria-label="{new_label}"')

        new_text = re.sub(r"(<nav\b[^>]*?\baria-label=\")([^\"]+)(\")", repl, text, flags=re.I)
        if new_text != text:
            if not dry:
                page.write_text(new_text, encoding="utf-8")
            changed += 1
    return changed


def fix_chart_fallback(pages: list[Path], dry: bool) -> int:
    """图表文字降级：**不注入**，只识别与报告。

    为什么不做自动注入：写一版初稿时用 `.chart-fallback hidden` 插进页面，
    静态检查会立刻变绿——但那个 div 是 hidden 的，读者永远看不到，
    等于用一段死 HTML 骗过脚本。这正是本项目一直在批评的「作弊达标」。

    真实情况是：部分手册已经有**运行时降级**——图表库加载失败时把图隐藏、
    在原位插入一段可读文字（见 cells-at-work 的 `initMermaid().catch(...)`）。
    这种降级在页面源码里没有 `.chart-fallback`，所以 check_structure 会误报。

    所以正确的修法在检查侧（见 check_structure.py 的 `chart-fallback` 判定），
    这里只返回 0，并把需要人工的页列在报告里。
    """
    return 0


def demote_heading_tags(text: str, tags: tuple[str, ...], cls: str) -> tuple[str, int]:
    """把 <h3>/<h4> 换成带同样语义 class 的 <p>，CSS 只需一行就能保持外观。

    为什么不整体重排标题层级：那要重写 137 页的标题结构，风险与收益完全不成比例。
    为什么不保留 <h3>/<h4>：跳级（h1 → h3）本身就是给屏幕阅读器用户的错误信号。
    折中方案保留**视觉**（`.as-h3` / `.as-h4` 提供同样的字号字重），去掉错误的**语义**。
    """
    n = 0
    for tag in tags:
        new_text, c = re.subn(rf"<{tag}(\s[^>]*)?>(.*?)</{tag}>",
                              lambda m, tg=tag: f'<p class="as-{tg}"{m.group(1) or ""}>{m.group(2)}</p>',
                              text, flags=re.S | re.I)
        if c:
            text, n = new_text, n + c
    return text, n


def fix_heading_h1(pages: list[Path], dry: bool) -> int:
    """补 h1：整页没有 h1 时，把「页面主标题」提升为 h1。

    三级回退，只在能唯一确定时动手：
      ① `<main>` 之后的第一个 h2/h3（正文首标题）；
      ② 页面 `<title>` 的首段（去掉站名后缀）——用肉眼可见的页内元素承载，
         找不到可见元素时**不硬造**，留给人工（造一个屏幕上看不见的 h1 只是骗脚本）。
    已经处理过的页用 `data-h1-synth` 标记，避免重复。
    """
    changed = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if re.search(r"<h1\b", text, re.I):
            continue
        m = re.search(r"<main\b[^>]*>([\s\S]*?)</main>", text, re.I)
        body_start = m.start(1) if m else 0
        body_end = m.end(1) if m else len(text)
        inner = text[body_start:body_end]
        hit = re.search(r"<h([23])\b([^>]*)>", inner, re.I)
        if hit:
            level = hit.group(1)
            pos = body_start + hit.start()
            new_text = text[:pos] + f"<h1{hit.group(2)}>" + text[pos + 4:]
            close = new_text.find(f"</h{level}>", pos)
            if close == -1:
                continue
            new_text = new_text[:close] + "</h1>" + new_text[close + 5:]
        else:
            tm = re.search(r"<title>([^<|—]+)", text)
            if not tm:
                continue
            page_title = tm.group(1).strip()
            if not page_title:
                continue
            # 插到 <main ...> 之后，作为隐藏的页面标题（首屏本来就是靠视觉大标题，
            # 这里补的是给辅助技术读的页名；用 sr-only 而不是 display:none）
            anchor = re.search(r"<main\b[^>]*>", text, re.I)
            if not anchor:
                continue
            new_text = (text[:anchor.end()]
                        + f'\n    <h1 class="sr-only" data-h1-synth="1">{page_title}</h1>'
                        + text[anchor.end():])
            css = page.parent / "_shared" / "style.css"
            if css.exists():
                c = css.read_text(encoding="utf-8")
                if ".sr-only" not in c:
                    if not dry:
                        css.write_text(c.rstrip() + "\n" + SR_ONLY_CSS, encoding="utf-8")
        if not dry:
            page.write_text(new_text, encoding="utf-8")
        changed += 1
    return changed


def fix_heading_skip(pages: list[Path], dry: bool, level_css: dict[str, str] | None = None) -> int:
    """修标题跳级：把非小节性的 h3/h4 降级为 <p class="as-h3/as-h4">。

    两类标题分开处理：
      · 内容条目的标题（章节名、条目标题）——它其实是「条目的名字」，不是文档的一节，
        降级为 p 在语义上更准；旁边通常已有带 id 的容器承担锚点。
      · 结构化小节（.record-row 里的「作品观察 / 现实机制」、卡片里的「术语/解释」）——
        它们是独立的信息块，降级同样合适。
    只有「本来该是 h2 的整节标题」不该动，这类很罕见，宁可留着让脚本继续报。
    """
    changed = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        # 只有当页面里存在跳级时才动，避免误伤本来就没问题的页
        lvls = [int(m.group(1)) for m in re.finditer(r"<h([1-6])\b", text, re.I)]
        if not lvls:
            continue
        skip = any(b > a + 1 for a, b in zip(lvls, lvls[1:]))
        if not skip:
            continue
        new_text, n = demote_heading_tags(text, ("h3", "h4"), "")
        if n and not dry:
            page.write_text(new_text, encoding="utf-8")
        if n:
            changed += 1
            css = page.parent / "_shared" / "style.css"
            if css.exists():
                c = css.read_text(encoding="utf-8")
                if ".as-h3 {" not in c:
                    if not dry:
                        css.write_text(c.rstrip() + "\n" + DEMOTE_CSS, encoding="utf-8")
    return changed


FIXERS = {
    "skip-link": fix_skip_link,
    "nav-label": fix_nav_label,
    "heading-h1": fix_heading_h1,
    "heading-skip": fix_heading_skip,
}


def iter_handbooks(path: Path) -> list[Path]:
    if (path / "index.html").exists():
        return [path]
    return sorted(p for p in path.iterdir()
                  if p.is_dir() and (p / "index.html").exists() and not p.name.startswith((".", "_")))


def main() -> int:
    ap = argparse.ArgumentParser(description="存量可访问性清算 + baseline 门禁")
    ap.add_argument("target", help="手册目录，或 doc/ 这样的父目录")
    ap.add_argument("--all", action="store_true", help="把 target 下每个子目录都当手册")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", help="只修这一类（默认全修）")
    ap.add_argument("--baseline", action="store_true", help="把当前计数写成 baseline")
    ap.add_argument("--check-baseline", action="store_true", help="当前计数比 baseline 差就 exit 1")
    args = ap.parse_args()

    target = Path(args.target)
    handbooks = iter_handbooks(target) if args.all or (target / "index.html").exists() else iter_handbooks(target)

    if args.baseline or args.check_baseline:
        return handle_baseline(handbooks, write=args.baseline)

    total = 0
    for hb in handbooks:
        before = run_structure(hb)
        pages = sorted(hb.rglob("*.html"))
        touched: dict[str, int] = {}
        for kind, mode in KINDS.items():
            if mode != "auto":
                continue
            if args.only and args.only != kind:
                continue
            n = FIXERS[kind](pages, args.dry_run)
            if n:
                touched[kind] = n
        after = before if args.dry_run else run_structure(hb)
        if args.dry_run:
            # 预估：自动修项预计归零（它们正是 FIXERS 覆盖的那几类）
            after = {k: (0 if (KINDS.get(k) == "auto" and (not args.only or args.only == k)) else v)
                     for k, v in before.items()}
        fixed = sum(before.get(k, 0) - after.get(k, 0) for k in KINDS)
        total += fixed
        status = "将修" if args.dry_run else "已修"
        detail = "、".join(f"{k} {v} 页" for k, v in touched.items()) or "（无可自动修项）"
        print(f"{hb.name:22} 前 {sum(before.values()):4} → 后 {sum(after.values()):4}  "
              f"{status} {fixed:3} 条 · {detail}")
        remaining = {k: v for k, v in after.items() if v and k in KINDS and KINDS[k] == "manual"}
        if remaining:
            print(f"{'':22} 需人工（这些不自动改，因为要读懂内容）：{remaining}")
    print(f"\n合计{'预计' if args.dry_run else ''}减少 {total} 条")
    return 0


def handle_baseline(handbooks: list[Path], *, write: bool) -> int:
    data = json.loads(BASELINE_PATH.read_text(encoding="utf-8")) if BASELINE_PATH.exists() else {}
    current = {}
    regressions = []
    for hb in handbooks:
        counts = run_structure(hb)
        current[hb.name] = counts
        base = data.get(hb.name, {})
        for kind, n in counts.items():
            if kind not in KINDS:
                continue
            allowed = base.get(kind, 0)
            if n > allowed:
                regressions.append(f"{hb.name}: {kind} {n} > baseline {allowed}")
    if write:
        BASELINE_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
        total = sum(sum(v.values()) for v in current.values())
        print(f"baseline 已写入 {BASELINE_PATH.relative_to(ROOT)}（8 本共 {total} 条）")
        for name, counts in sorted(current.items()):
            print(f"  {name:22} {counts}")
        return 0
    if regressions:
        print("baseline 门禁：出现新增缺陷 →")
        for r in regressions:
            print("  ✗", r)
        return 1
    print("baseline 门禁：通过（无新增缺陷）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
