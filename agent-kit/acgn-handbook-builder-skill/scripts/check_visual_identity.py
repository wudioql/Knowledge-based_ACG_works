#!/usr/bin/env python3
"""
视觉身份指纹比对（验证矩阵 12d）——判「两本手册并排看，像不像同一个东西」。

为什么它不进 12c：12c 判的是**版式骨架**（目录在哪、怎么显隐、大纲什么形态），
要 playwright + 语料，缺一个就 SKIP。但「每本手册的视觉身份要低相似」是交付的硬要求，
落在默认环境里必须**真的跑起来**——所以它只依赖 Python 3 标准库，读 CSS 源码算指纹。

为什么静态就够：12c 拒绝静态解析，因为「类名与断点数值推不出视图」。这里取的不是源码表面，
而是**最终呈现出来的视觉参数**：正文与标题的字号倍率、主色的色相、圆角家族、接地色明度、
字面衬线/无衬线、动效层级。这六项换了变量名也不会变，改一个 rem 数值也不会误伤——
它们恰好是「两本手册长得像」的六个主要来源。

六个识别位（值都从 CSS 计算，不看类名）：
  ① 字号反差    max(font-size) ÷ 16px  →  <2 / 2–4 / 4–6 / ≥6
  ② 接地明度    背景色平均亮度           →  深 / 中 / 浅
  ③ 主色色相    强调类变量加权投票       →  红/橙/黄/绿/青/蓝/紫/品红/无
  ④ 圆角家族    border-radius 众数       →  锐角 / 微圆 / 大圆 / 药丸
  ⑤ 字面         衬线 / 混排 / 无衬线
  ⑥ 动效层级     @keyframes 与 transition 计数 → 入场 / 过渡 / 静

判定口径：与**任一本兄弟手册**撞 ≥4 位 → FAIL；撞 3 位 → WARN；≤2 位 → PASS。
阈值来自实测标定：现存 8 本里最像的一对（planet-es ↔ shinsekai-yori、cells-at-work ↔ nausicaa）
撞 5 位，4 位档有 8 对，3 位档 10 对。把 FAIL 线放在 4 位，等于「已上线手册的历史债务不追溯，
新手册不许再走进 4 位以上」。本脚本对兄弟手册只作提示，不替既有手册翻案。

用法：
  python3 check_visual_identity.py <handbook-dir>
    [--corpus <doc-root>]   兄弟手册所在目录；不给则自动向上找 doc/
    [--json <file>]         把六位指纹与命中明细写出来
退出码：0 = 无 FAIL（可能 WARN）/ 1 = 有 FAIL / 2 = 参数或语料不可用（记 SKIP）
"""

from __future__ import annotations

import argparse
import colorsys
import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

# 撞位阈值。FAIL 线定在 4：实测最像的一对是 5/6，4/6 有 8 对——4 位已是「同一种东西的两件外衣」。
FAIL_HITS = 4
WARN_HITS = 3

AXES = [
    ("字号反差", "type", "标题与正文的倍率"),
    ("接地明度", "ground", "底色是深/中/浅"),
    ("主色色相", "accent", "强调色的色相家族"),
    ("圆角家族", "radius", "按钮与卡片的圆角口感"),
    ("字面", "typeface", "衬线 / 混排 / 无衬线"),
    ("动效层级", "motion", "入场动画 / 只做过渡 / 基本静止"),
]

# 色相分桶的边界（度）。分桶而不是比数值：色相差 3° 人眼分不出，差 40° 才是另一个颜色。
HUE_EDGES = [("红", 15), ("橙", 45), ("黄", 70), ("绿", 160),
             ("青", 195), ("蓝", 255), ("紫", 290), ("品红", 345), ("红", 376)]

SANS_HINTS = ("sans", "hei", "system-ui", "arial", "helvetica", "inter",
              "work sans", "gothic", "yahei", "pingfang", "lato", "roboto")
SERIF_HINTS = ("serif", "song", "mincho", "times", "lora", "garamond",
               "georgia", "ming", "宋", "楷")


def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.S)


def hex_to_hls(value: str):
    h = value.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    return hue * 360, light, sat


def hue_bucket(hue: float) -> str:
    hue %= 360
    for name, edge in HUE_EDGES:
        if hue < edge:
            return name
    return "红"


def css_path(root: Path) -> Path | None:
    for rel in ("_shared/style.css", "style.css"):
        p = root / rel
        if p.exists():
            return p
    cands = sorted(root.glob("_shared/*.css")) + sorted(root.glob("*.css"))
    return cands[0] if cands else None


def fingerprint(root: Path) -> dict:
    src = css_path(root)
    if src is None:
        return {}
    text = strip_comments(src.read_text(encoding="utf-8", errors="replace"))

    # —— 变量表：把 var(--x) 尽量解析到字面值，免得「值写在变量里」就漏判 ——
    var = {m.group(1).lower(): m.group(2).strip()
           for m in re.finditer(r"(--[a-z0-9-]+)\s*:\s*([^;{}]+);", text, re.I)}

    def resolve(value: str, depth: int = 0) -> str:
        if depth > 6:
            return value
        m = re.fullmatch(r"var\(\s*(--[a-z0-9-]+)\s*(?:,[^)]*)?\)", value.strip(), re.I)
        if m and m.group(1).lower() in var:
            return resolve(var[m.group(1).lower()], depth + 1)
        return value

    # ① 字号反差：取最大字号 ÷ 16。rem/em 按 16 折算，clamp 取最大值。
    sizes: list[float] = []
    sizes += [float(x) * 16 for x in re.findall(r"font-size:\s*([0-9.]+)(?:rem|em)\b", text)]
    sizes += [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)px\b", text)]
    sizes += [float(x) * (16 if u in ("rem", "em") else 1)
              for x, u in re.findall(r"font-size:\s*clamp\([^)]*?([0-9.]+)(rem|em|px)\)", text)]
    display = max(sizes) if sizes else 16.0
    ratio = display / 16.0
    type_band = "<2" if ratio < 2 else "2–4" if ratio < 4 else "4–6" if ratio < 6 else "≥6"

    # ② 接地明度：背景声明的亮度均值。深色站与浅色纸是第一眼最大差别。
    lights: list[float] = []
    for m in re.finditer(r"(?:^|[;{])\s*background(?:-color)?\s*:\s*([^;}]+)", text, re.I):
        hx = re.search(r"#(?:[0-9a-fA-F]{6})", resolve(m.group(1)))
        if hx:
            parsed = hex_to_hls(hx.group(0))
            if parsed:
                lights.append(parsed[1])
    mean_light = sum(lights[:10]) / len(lights[:10]) if lights else 0.9
    ground = "深" if mean_light < 0.30 else "中" if mean_light < 0.62 else "浅"

    # ③ 主色色相：只在「名字看起来是强调色」的变量里投票，按饱和度加权。
    vote: Counter = Counter()
    for name, value in var.items():
        if not re.search(r"accent|primary|crimson|gold|cinnabar|azurite|amber|cyan|teal|brand", name):
            continue
        hx = re.search(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", resolve(value))
        if not hx:
            continue
        parsed = hex_to_hls(hx.group(0))
        if parsed and parsed[2] >= 0.30:
            vote[hue_bucket(parsed[0])] += 1 + 2 * parsed[2]
    if not vote:  # 没有可识别变量名时退回「全表最饱和的那批颜色」
        for hx in re.findall(r"#(?:[0-9a-fA-F]{6})\b", text):
            parsed = hex_to_hls(hx)
            if parsed and parsed[2] >= 0.45:
                vote[hue_bucket(parsed[0])] += parsed[2] ** 2
    accent = vote.most_common(1)[0][0] if vote else "无"

    # ④ 圆角家族：众数。药丸（≥100px）与锐角（≤3px）是两种完全不同的语气。
    radius: Counter = Counter()
    for value, unit in re.findall(r"border-radius:\s*([0-9.]+)(px|rem)", text):
        px = float(value) * (16 if unit == "rem" else 1)
        radius["药丸" if px >= 100 else "锐角" if px <= 3 else "微圆" if px <= 10 else "大圆"] += 1
    radius_family = radius.most_common(1)[0][0] if radius else "无"

    # ⑤ 字面：把 font-family 声明与字体变量一起摊平，看有没有衬线/无衬线家族。
    stacks = [resolve(m.group(1)) for m in
              re.finditer(r"font-family\s*:\s*([^;{}]+)[;}]", text)]
    stacks += [resolve(v) for v in var.values()
               if re.search(r"serif|sans|hei|song|mincho|inter|lora|garamond|georgia|times|arial|helvetica|system-ui", v, re.I)]
    # 注意：`sans-serif` 里含子串 `serif`。不先剥离，所有无衬线站点都会被判成「混排」——
    # 这种假阳性会让闸门整体失效（每本都撞同一位，等于这一位没在判）。
    lowered = " ".join(stacks).lower()
    lowered_no_sans_serif = lowered.replace("sans-serif", " ").replace("sans serif", " ")
    has_serif = any(h in lowered_no_sans_serif for h in SERIF_HINTS)
    has_sans = any(h in lowered for h in SANS_HINTS)
    typeface = "衬线" if has_serif and not has_sans else "混排" if has_serif else "无衬线"

    # ⑥ 动效层级：入场动画（≥2 段 keyframes）比「只做 transition」高一层，都没有则静止。
    keyframes = len(re.findall(r"@keyframes", text))
    transitions = len(re.findall(r"transition\s*:", text))
    motion = "入场" if keyframes >= 2 else "过渡" if transitions >= 2 else "静"

    return {
        "type": type_band, "ground": ground, "accent": accent,
        "radius": radius_family, "typeface": typeface, "motion": motion,
        "_raw": {"display_px": round(display, 1), "ratio": round(ratio, 2),
                 "mean_light": round(mean_light, 3), "keyframes": keyframes,
                 "transitions": transitions, "css": str(src)},
    }


def find_corpus(root: Path) -> Path | None:
    """兄弟手册目录：向上找 doc/，且其中至少还有一本别的手册。"""
    for parent in [root.parent, *root.parent.parents][:8]:
        if parent.name == "doc" and parent.is_dir():
            return parent
        if (parent / "_data" / "handbooks.json").exists() and (parent / "doc").is_dir():
            return parent / "doc"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="视觉身份指纹比对（12d）")
    ap.add_argument("dir")
    ap.add_argument("--corpus", help="兄弟手册所在目录（默认向上找 doc/）")
    ap.add_argument("--json")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2
    if css_path(root) is None:
        print(f"[错误] {root} 下找不到 _shared/style.css", file=sys.stderr)
        return 2

    corpus = Path(args.corpus).resolve() if args.corpus else find_corpus(root)
    mine = fingerprint(root)
    if not mine:
        print(f"[错误] 无法从 {root} 读出视觉指纹", file=sys.stderr)
        return 2

    peers: list[tuple[str, dict]] = []
    if corpus and corpus.is_dir():
        for d in sorted(corpus.iterdir()):
            if not d.is_dir() or d.resolve() == root:
                continue
            if d.name.startswith((".", "_")) or d.name == "audits":
                continue
            fp = fingerprint(d)
            if fp:
                peers.append((d.name, fp))

    print("=" * 72)
    print(f"视觉身份指纹  {root.name}")
    print("=" * 72)
    labels = {k: label for label, k, _ in AXES}
    for label, key, meaning in AXES:
        raw = mine["_raw"]
        extra = ""
        if key == "type":
            extra = f"  最大字号 {raw['display_px']}px ÷ 16 = {raw['ratio']}×"
        elif key == "ground":
            extra = f"  平均亮度 {raw['mean_light']}"
        print(f"  {label}  {mine[key]:<6} ← {meaning}{extra}")

    if not peers:
        print("-" * 72)
        print("结果：SKIP —— 没有兄弟手册可比（不是 PASS）")
        print("      语料目录用 --corpus 指定；独立安装 skill 时没有语料属正常，写进「已知限制」。")
        if args.json:
            Path(args.json).write_text(json.dumps(
                {"dir": str(root), "fingerprint": mine, "peers": [], "status": "SKIP"},
                ensure_ascii=False, indent=2), encoding="utf-8")
        # 退出码 2 = 未运行。没有语料就没有比对，「没比过」不是 PASS。
        return 2

    rows, worst = [], (0, "", [])
    for name, fp in peers:
        hits = [labels[k] for _, k, _ in AXES if fp[k] == mine[k]]
        rows.append((len(hits), name, hits))
        if len(hits) > worst[0]:
            worst = (len(hits), name, hits)
    rows.sort(reverse=True)

    print("-" * 72)
    print("  与兄弟手册的撞位（同一识别位上取值相同）")
    fail_rows = [(n, name, h) for n, name, h in rows if n >= FAIL_HITS]
    warn_rows = [(n, name, h) for n, name, h in rows if n == WARN_HITS]
    for n, name, hits in rows:
        mark = "✗" if n >= FAIL_HITS else "!" if n == WARN_HITS else "✓"
        print(f"  {mark} {n}/6  {name:<22} {'、'.join(hits) if hits else '（全不同）'}")

    # 反向验证的抓手：单看一本看不出问题，脚本必须能说出「跟谁像、像在哪」。
    # 若某本手册跟所有兄弟都 ≤2 位，也要明说——「没撞」和「没比过」是两件事。
    print("-" * 72)
    status = "FAIL" if fail_rows else "WARN" if warn_rows else "PASS"
    if fail_rows:
        n, name, hits = fail_rows[0]
        print(f"结果：FAIL —— 与 {name} 撞 {n}/6 位（{'、'.join(hits)}）")
        print(f"      阈值：撞 ≥{FAIL_HITS} 位 FAIL / {WARN_HITS} 位 WARN。视觉身份要先于内容开始做，")
        print("      改法在 references/visual-theme-factory.md 第 2 节（换隐喻来源）与第 6 节（C2/C7）。")
        print("      只换类名、只改 rem 数值不算修复——这六位不看名字。")
    elif warn_rows:
        n, name, hits = warn_rows[0]
        print(f"结果：WARN —— 与 {name} 撞 {n}/6 位（{'、'.join(hits)}）")
        print("      两本并排仍可区分，但下一本如果也落在同一组取值上，三本就同质了。")
        print("      在计划里写明是「刻意沿用」还是「巧合」——刻意沿用要给出理由。")
    else:
        print(f"结果：PASS —— 最像的一本撞 {worst[0] if worst[1] else 0}/6 位"
              f"{'（' + worst[1] + '：' + '、'.join(worst[2]) + '）' if worst[1] else ''}")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "dir": str(root), "fingerprint": mine, "thresholds": {"fail": FAIL_HITS, "warn": WARN_HITS},
            "peers": [{"name": name, "hits": n, "same": hits} for n, name, hits in rows],
            "status": status,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入 {args.json}")

    return 1 if fail_rows else 0


if __name__ == "__main__":
    sys.exit(main())
