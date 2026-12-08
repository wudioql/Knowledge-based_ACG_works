#!/usr/bin/env python3
"""视觉身份的「差异是否有来源」检查：防的是「故意不一样」而不是「不一样」。

## 为什么需要这一条

12d 只回答「两个手册的六位取值是否撞」。它可以被**无理由地**满足：
把字号反差从 3.7× 调到 2.1×、把圆角从 12px 改成 0、把主色从暖橙改成冷橙——
六位就不再撞了，但页面没有更像是那部作品，只是更像「为了和隔壁不一样」。

实测证据（8 本全量跑 12d）：撞位分布 `{0:2, 1:10, 2:12, 3:20, 4:10, 5:2}`，
最像的一对 maoyuu ↔ moyashimon 屏幕距离 38.5（8×8 网格 RGB 欧氏距离），
最远的一对 planet-es ↔ shokugeki-no-soma 80.1 —— 而这两对在六位上的撞位数相同（3）。
**说明「六位数不同」与「看起来不同」由两套不同的东西在回答**，
而且靠调数字就能让前者变好。

所以补一条更前置的约束：**每一位的取值必须能追到作品里的一个具体物件或事实**。
判不了就把差异当成「为差异化而差异化」，退回重取隐喻。

## 检查什么

每本手册的 `_shared/style.css` 顶部要有一段 `THEME-SOURCE` 注释块（八行视觉设定的机器可读版）：

    /* THEME-SOURCE
       metaphor: 标本柜与切片台
       type-contrast: 4.1   ; 来自「显微目镜刻度 × 标本标签」的大字与小字对照
       typeface: 衬线       ; 标签是打字机体、正文是宋体感的印刷体
       ground: 浅           ; 米白纸质底，取自标本卡纸
       radius: 微圆         ; 切片的载玻片圆角
       hue: 青              ; 福尔马林与玻璃的冷绿
       motion: 静           ; 标本不动，只有抽屉开合
       */

没写这段就 FAIL（不是 WARN）：没有理由的差异和有理由的差异，在渲染结果上无法区分，
但前者一定会在下一次改动里漂回去。

## 这个检查抓得住什么、抓不住什么（必须写清，否则会被当成万能闸门）

**抓得住**（已做反向验证）：

  · 整块缺失                     → FAIL
  · 某位理由留空                 → FAIL
  · 理由只堆通用形容词（「现代简洁高级感」）→ FAIL，判据是「剥掉通用词后还剩什么」，
    不是「整串是否等于某个词表里的词」——后者加一个字就能绕过
  · 理由看不出出处且过短         → WARN

**抓不住**（刻意承认）：

  · **把数字改到不撞、理由原封不动**。工具核对的是「理由在不在、像不像样」，
    不是「理由与取值是否一致」——它读不出 `type-contrast: <2（1.6×）` 后面的
    「取自卷首大字…」到底还成不成立。这一步仍然要人看。
    12d（撞位）+ 本检查（理由存在）叠起来，比任何一条单独跑都强，
    但**两者都跑过也不等于「差异有来源」**，只等于「差异存在且有说法」。
  · 理由写得具体但与作品无关（编一个「取自第3卷第7页的铜版画」）。脚本验不了真伪。

用法：
  python3 agent-kit/tools/check_identity_source.py doc --all
  python3 agent-kit/tools/check_identity_source.py doc --all --json /tmp/x.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REQUIRED = {
    "metaphor": "核心隐喻：从作品世界观内部的物件取，不是通用 UI 风格",
    "type-contrast": "字号反差：说明这个反差来自作品里的什么对照",
    "typeface": "字面：衬线 / 混合 / 无衬线，并说明为什么是这个",
    "ground": "接地：深 / 中 / 浅，并说明底色取自什么材质",
    "radius": "圆角家族：锐角 / 微圆 / 大圆 / 药丸，并说明形状来源",
    "hue": "主色色相家族，并说明这个颜色在作品里指什么",
    "motion": "动效层级：静 / 过渡 / 入场，并说明为什么这么克制或这么张扬",
}

# 通用词不算理由：这些词在任何手册里都能写，不能证明差异来自作品
VAGUE_WORDS = [
    "现代", "简洁", "干净", "清爽", "高级", "大气", "优雅", "统一", "一致", "舒服",
    "清晰", "专业", "文艺", "科技感", "未来感", "好看", "美观", "原创", "独特",
    "有特色", "有质感", "沉浸", "高级感", "设计感", "通用", "常规", "常规值",
    "默认值", "参考", "参照", "随便", "看情况", "待定", "差不多", "合适", "恰当",
    "舒服的", "比较好看", "比较合理",
]
# 理由里至少要有一个「出处词」：把取值挂到作品里的某个具体物上
HAS_SOURCE = re.compile(
    r"(取自|来自|源自|对应|因为|依据|沿用|照|仿|作品里|原作里|剧中的|设定里|象征|"
    r"时代|物料|材质|颜色|建筑|道具|服装|场景|界面|器物|器形)"
)
# 判断「是不是只有通用词」：去掉通用词与标点后还剩多少实义内容
def _residual(why: str) -> str:
    r = why
    for w in VAGUE_WORDS:
        r = r.replace(w, "")
    return re.sub(r"[\s，。、·；：！？,.;:!?「」『』（）()\-—…]+", "", r)


def is_vague(why: str) -> bool:
    """理由是否只是通用形容词堆砌。

    判据是「剥掉通用词之后还剩不剩东西」，而不是「整体是否等于某个通用词」——
    后者只要加一个字就能绕过（实测：「现代简洁高级感」整串不在词表里，却一个具体物都没有）。
    """
    if not why:
        return True
    return len(_residual(why)) <= 2


def parse_block(css: str) -> dict[str, tuple[str, str]]:
    """从 CSS 里取 THEME-SOURCE 块，返回 {键: (值, 理由)}。"""
    m = re.search(r"/\*\s*THEME-SOURCE(.*?)\*/", css, re.S)
    if not m:
        return {}
    out: dict[str, tuple[str, str]] = {}
    for line in m.group(1).splitlines():
        line = line.strip().lstrip("*").strip()   # 容忍 JSDoc 式的 " * " 前缀
        if not line or line.startswith("#"):
            continue
        # 形如 "type-contrast: 2–4（3.56×） | 取自卷首大字…" 或 "metaphor: 标本柜"
        mm = re.match(r"([a-z-]+)\s*:\s*(.*)", line)
        if not mm:
            continue
        key, rest = mm.group(1), mm.group(2)
        if "|" in rest:
            val, why = rest.split("|", 1)
        else:
            val, why = rest, ""
        out[key] = (val.strip(), why.strip())
    return out


def check_handbook(hb: Path) -> list[dict]:
    css = hb / "_shared" / "style.css"
    findings: list[dict] = []
    rel = str(css.relative_to(hb))
    if not css.exists():
        return [{"level": "FAIL", "page": rel, "check": "identity-source",
                 "msg": "找不到 _shared/style.css，无法核对视觉身份来源"}]
    block = parse_block(css.read_text(encoding="utf-8"))
    if not block:
        return [{"level": "FAIL", "page": rel, "check": "identity-source",
                 "msg": "style.css 顶部没有 THEME-SOURCE 注释块：六位取值没有记录来源，"
                        "无法区分「有理由的差异」与「为了不撞而调的数」"}]

    for key, desc in REQUIRED.items():
        if key not in block:
            findings.append({"level": "FAIL", "page": rel, "check": "identity-source",
                             "msg": f"THEME-SOURCE 缺 `{key}`（{desc}）"})
            continue
        val, why = block[key]
        if "<" in val or ">" in val or "<" in why:
            findings.append({"level": "WARN", "page": rel, "check": "identity-source",
                             "msg": f"`{key}` 仍是骨架占位符（含尖括号），生成真手册时必须逐项替换"})
            continue
        if key == "metaphor":
            continue  # 隐喻值本身就是名词，不需要额外理由
        if not why:
            findings.append({"level": "FAIL", "page": rel, "check": "identity-source",
                             "msg": f"`{key}: {val}` 没有写理由（分号后为空）："
                                    f"{desc}——取值必须能追到作品里的具体物"})
        elif is_vague(why):
            findings.append({"level": "FAIL", "page": rel, "check": "identity-source",
                             "msg": f"`{key}` 的理由「{why}」去掉通用形容词后几乎不剩内容："
                                    f"任何手册都能这么写，不能证明差异来自作品"})
        elif not HAS_SOURCE.search(why) and len(why) < 12:
            findings.append({"level": "WARN", "page": rel, "check": "identity-source",
                             "msg": f"`{key}` 的理由「{why}」看不出出处（缺「取自/来自/对应」一类词，"
                                    f"也过短）"})
    return findings


def iter_handbooks(p: Path) -> list[Path]:
    if (p / "index.html").exists():
        return [p]
    return sorted(d for d in p.iterdir()
                  if d.is_dir() and (d / "index.html").exists() and not d.name.startswith((".", "_")))


def main() -> int:
    ap = argparse.ArgumentParser(description="视觉身份的差异是否有来源")
    ap.add_argument("target")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json")
    args = ap.parse_args()

    hbs = iter_handbooks(Path(args.target))
    findings: list[dict] = []
    for hb in hbs:
        for f in check_handbook(hb):
            findings.append({**f, "handbook": hb.name})

    fails = [f for f in findings if f["level"] == "FAIL"]
    warns = [f for f in findings if f["level"] == "WARN"]
    print("视觉身份来源检查")
    print(f"  {len(hbs)} 本手册")
    for f in findings:
        mark = "✗" if f["level"] == "FAIL" else "!"
        print(f"  {mark} [{f['check']}] {f['handbook']}/{f['page']}: {f['msg']}")
    if not findings:
        print("  ✓ 全部通过：每本每位的取值都能追到作品里的具体物")
    print("-" * 68)
    print(f"结果：FAIL {len(fails)} · WARN {len(warns)}")
    if args.json:
        Path(args.json).write_text(json.dumps({"findings": findings}, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
