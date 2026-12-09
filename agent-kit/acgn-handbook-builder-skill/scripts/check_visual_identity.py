#!/usr/bin/env python3
"""视觉身份指纹比对（验证矩阵 12d）——判「两本手册并排看，像不像同一个东西」。

## 为什么改了实现（2026-12）

原实现只读 CSS 源码：取 `font-size` 的**最大值**、数 `@keyframes` 的**条数**、
收集所有 `font-family` 声明、对 `border-radius` 取**众数**。这里有个致命缺陷，
实测过：把 `orb` 的 CSS 原样复制，只在末尾追加 5 行**没有任何元素引用**的规则
（三条 `border-radius`、两段空 `@keyframes`），六位从 6/6 撞位掉到 3/6，
判定从 FAIL 变成 WARN，而页面**一个像素都没变**。「只换类名不算修复」这句纪律，
脚本自己没守住。

现在的做法：**量渲染后的生效值**。

  ① 字号反差   真实 h1/h2 的 computed font-size ÷ 正文 computed font-size
  ② 接地明度   body 的 computed 背景色（含 alpha 合成）的亮度
  ③ 主色色相   代表元素（主按钮/强调标签/当前页导航）的 computed color / background
               加权投票，按色相分桶
  ④ 圆角家族   卡片与按钮的 computed border-radius 众数
  ⑤ 字面       标题与正文的**实际命中字族**（用 canvas 量宽度指纹判断衬线/无衬线）
  ⑥ 动效层级   实际运行的 transition / animation 数量与时长

这六位只有在浏览器里才成立，所以本脚本需要 playwright。**没有浏览器就记 SKIP（退出码 2），
绝不回退到读源码**——回退等于把刚修掉的漏洞又装回去。

判定口径：与**任一本兄弟手册**撞 ≥4 位 → 记为「高度相似」；撞 3 位 → 记为「值得并排看」；
≤2 位 → 无提示。**默认不阻断退出码**（除非加 `--strict`）。

为什么默认不做闸门：撞位计数对现存 8 本的实际分布是「最高 2/6」，阈值 4 位对整库
永不触发；对「同等多样的新手册」又有约一半概率误杀（见 .agent-audits/identity-review-20261208）。
一个「要么永远绿、要么一半误报」的判据不适合当阻断线，所以它降级为**提示项**：
输出可读信号，交给人并排看。

真正判「像不像」的是 **屏幕距离**（首页截图的 8x8x3 色彩网格欧氏距离）——它是连续量，
能看见六位看不见的东西（字体、密度、留白、装饰）。实测排序与肉眼一致：
maoyuu↔moyashimon 38.5（最近）、planet-es↔shokugeki 80.1（最远）。
所以本脚本两种信号一起输出，**两者不一致时以并排截图为准**，不以任何一条数字为准。

用法：
  python3 check_visual_identity.py <handbook-dir>
    [--corpus <doc-root>]   兄弟手册所在目录；不给则自动向上找 doc/
    [--json <file>]         把六位指纹、撞位明细与屏幕距离写出来
    [--shots <dir>]         顺带把各本首页截图存下来，便于并排复核
    [--no-screen]           跳过屏幕距离（快，但少一个判据）
退出码：0 = 已跑完（默认即使撞位很高也是 0，因为它是提示项）/ 1 = 加了 --strict 且撞 ≥4 位 /
        2 = 参数、语料或浏览器不可用（记 SKIP）
        注意：**退出码 0 不等于「视觉身份合格」**，只等于「跑完了」。合格与否看输出里的
        撞位明细 + 屏幕距离 + 并排截图。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

# 撞位阈值。FAIL 线定在 4：4/6 已是「同一种东西的两件外衣」。
FAIL_HITS = 4
WARN_HITS = 3

AXES = [
    ("字号反差", "type", "标题与正文的实测字号倍率"),
    ("接地明度", "ground", "body 实测底色亮度的分档"),
    ("主色色相", "accent", "代表元素实测强调色的色相家族"),
    ("圆角家族", "radius", "卡片与按钮的实测圆角口感"),
    ("字面", "typeface", "标题与正文的实际命中字族"),
    ("动效层级", "motion", "实际生效的过渡与动画"),
]

# 注入到页面里跑的探针。返回六个位的**原始测量值**；
# 分桶（深/中/浅、锐角/微圆…）留在这里做，页面侧只负责如实测量。
PROBE_JS = r"""
() => {
  const cs = (el) => el ? getComputedStyle(el) : null;
  const px = (v) => parseFloat(v) || 0;
  const rgb = (s) => {
    const m = String(s).match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[,\s/]+/).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  };
  // 沿祖先链做 alpha 合成，得到「这块地方实际是什么颜色」
  const compositeBg = (el) => {
    let node = el, r = 255, g = 255, b = 255;
    const chain = [];
    while (node) { chain.push(node); node = node.parentElement; }
    for (const n of chain.reverse()) {
      const c = rgb(cs(n).backgroundColor);
      if (c && c.a > 0) {
        r = c.r * c.a + r * (1 - c.a);
        g = c.g * c.a + g * (1 - c.a);
        b = c.b * c.a + b * (1 - c.a);
      }
    }
    return [r, g, b].map((v) => Math.round(v));
  };
  const lum = ([r, g, b]) => {
    const f = (v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const hex2hsl = (s) => {
    const m = String(s).match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    let [r, g, b, a] = m[1].split(/[,\s/]+/).map(Number);
    if (a === undefined) a = 1;
    if (a < 0.35) return null;                 // 太淡，不作为强调色
    r /= 255; g /= 255; b /= 255;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    const l = (mx + mn) / 2, d = mx - mn;
    const sat = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    let h = 0;
    if (d !== 0) {
      if (mx === r) h = ((g - b) / d) % 6;
      else if (mx === g) h = (b - r) / d + 2;
      else h = (r - g) / d + 4;
      h *= 60; if (h < 0) h += 360;
    }
    return { h, s: sat, l };
  };

  // 正文基准字号：优先 <main> 内最长段落的字号
  const paras = [...document.querySelectorAll('main p, article p, .content p, p')]
    .filter((p) => (p.textContent || '').trim().length > 60);
  const bodySize = paras.length ? px(cs(paras[0]).fontSize) : 16;

  // ① 标题字号（取最大的 h1/h2/h3 实测值）
  const heads = [...document.querySelectorAll('h1, h2, h3')];
  const headSizes = heads.map((h) => px(cs(h).fontSize)).filter((v) => v > 0);
  const displaySize = headSizes.length ? Math.max(...headSizes) : 16;
  const h1 = document.querySelector('h1') || document.querySelector('h2');

  // ② 接地
  const bodyBg = compositeBg(document.body);
  const groundLum = lum(bodyBg);

  // ③ 强调色：主按钮、强调标签、当前页导航
  const candidates = [
    ...document.querySelectorAll('a[class*=btn], .btn, button, [class*=button], [class*=cta]'),
    ...document.querySelectorAll('[class*=accent], [class*=primary], [class*=badge], [class*=tag], [class*=pill]'),
    ...document.querySelectorAll('nav a[aria-current], nav .is-active, [aria-current=page]'),
  ].slice(0, 120);
  const accents = [];
  for (const el of candidates) {
    const c = cs(el);
    const fromBg = rgb(c.backgroundColor);
    if (fromBg && (fromBg.a === undefined || fromBg.a > 0.5)) {
      const hsl = hex2hsl(c.backgroundColor);
      if (hsl && hsl.s > 0.18) accents.push(hsl);
    }
    const hslFg = hex2hsl(c.color);
    if (hslFg && hslFg.s > 0.30 && hslFg.l > 0.15 && hslFg.l < 0.85) accents.push(hslFg);
  }

  // ④ 圆角：卡片与按钮
  // 圆角：沿每个可见块的四角取半径，按**角**计数（不去重元素），
  // 这样 20 张圆角卡片 = 20 票，而不是「最大值 20px」。
  // 注意 border-radius 是简写：computed 值可能是 "20px" 也可能是 "16px 16px 16px 16px"，
  // 甚至 "50%"。百分比折不出来就跳过该角，但要记下来（报告里会显示样本数）。
  const radii = [];
  const radEls = [...document.querySelectorAll('div, section, article, a, button, figure, li, table, td, th')].slice(0, 600);
  for (const el of radEls) {
    const rect = el.getBoundingClientRect();
    if (!(rect.width > 60 && rect.height > 30 && rect.width < 2400)) continue;
    const s = cs(el);
    const parts = [s.borderTopLeftRadius, s.borderTopRightRadius,
                   s.borderBottomRightRadius, s.borderBottomLeftRadius];
    for (const p of parts) {
      if (String(p).includes('%')) { radii.push({ v: -1, w: 0 }); continue; }  // 百分比角，单独计
      const v = parseFloat(p);
      if (Number.isFinite(v) && v > 0) radii.push({ v, w: 1 });   // 0px = 直角，本身不投票
    }
  }

  // ⑤ 字面：标题与正文的实际字体族字符串
  const headFont = h1 ? cs(h1).fontFamily : '';
  const bodyFont = paras.length ? cs(paras[0]).fontFamily : '';
  // 用 canvas 量「中文字形的宽度差」判断标题是不是真的落到了另一类字族
  const cv = document.createElement('canvas').getContext('2d');
  const measure = (font) => {
    cv.font = '40px ' + font;
    return cv.measureText('知识手册图谱').width;
  };
  const serifW = measure('serif');
  const sansW = measure('sans-serif');
  const headW = headFont ? measure(headFont) : 0;
  // 环境是否具备「能分辨衬线/无衬线」的中文字体：没有中文字体时两者宽度相同，
  // 这时 canvas 这条路失效，必须如实标为「测不了」，不能拿"未知"去和别人的"未知"撞位。
  const canTellTypeface = Math.abs(serifW - sansW) > 0.5;
  const span = Math.abs(serifW - sansW) || 1;
  const serifKinship = canTellTypeface && headW ? (headW - sansW) / span : null;

  // ⑥ 动效：实际生效的 transition / animation
  const animated = [...document.querySelectorAll('body *')].slice(0, 1500);
  let trans = 0, anims = 0, animMs = 0;
  const seen = new Set();
  for (const el of animated) {
    if (seen.has(el.tagName + '.' + el.className)) continue;
    seen.add(el.tagName + '.' + el.className);
    const s = cs(el);
    if (s.transitionDuration && s.transitionDuration !== '0s') trans += 1;
    if (s.animationName && s.animationName !== 'none') {
      anims += 1;
      animMs = Math.max(animMs, px(s.animationDuration) * 1000);
    }
  }

  return {
    bodySize, displaySize, groundLum, bodyBg,
    accents, radii, headFont, bodyFont, serifKinship, canTellTypeface, serifW, sansW,
    trans, anims, animMs,
    counts: { heads: heads.length, paras: paras.length, candidates: candidates.length },
  };
}
"""


def bucket_axis(raw: dict) -> dict:
    """把测量值分桶成六位。分桶边界与旧版一致，只有输入从「源码文本」换成了「渲染值」。"""
    ratio = (raw["displaySize"] / raw["bodySize"]) if raw["bodySize"] else 0
    type_band = "<2" if ratio < 2 else "2–4" if ratio < 4 else "4–6" if ratio < 6 else "≥6"

    light = raw["groundLum"]
    ground = "深" if light < 0.30 else "中" if light < 0.62 else "浅"

    # 色相投票：按饱和度加权，桶边界沿用旧表
    edges = [("红", 15), ("橙", 45), ("黄", 70), ("绿", 160),
             ("青", 195), ("蓝", 255), ("紫", 290), ("品红", 345), ("红", 376)]
    votes: dict[str, float] = {}
    for hsl in raw["accents"]:
        h = hsl["h"] % 360
        name = next((n for n, e in edges if h < e), "红")
        votes[name] = votes.get(name, 0.0) + 1.0 + 2.0 * hsl["s"]
    accent = max(votes, key=votes.get) if votes else "无"

    # 圆角：只数「真的有圆角的角」，按角取众数。
    # 为什么排除 0px：任何页面里绝大多数容器本来就是直角，把 0 计入会让一个
    # 1000+ 票的「0」淹没真正的设计选择（实测 orb 的卡片有 68 张 6px + 26 张 3px，
    # 却被 1062 个 0px 角判成「锐角」）。一个圆角都没有 → 全直角，这是取值不是缺失。
    buckets: dict[str, int] = {}
    pct_corners = 0
    for r in raw["radii"]:
        v = r["v"]
        if v < 0:
            pct_corners += 1
            continue
        name = "药丸" if v >= 100 else "锐角" if v <= 3 else "微圆" if v <= 10 else "大圆"
        buckets[name] = buckets.get(name, 0) + 1
    if pct_corners:
        buckets["药丸"] = buckets.get("药丸", 0) + pct_corners
    radius = max(buckets, key=buckets.get) if buckets else "全直角"

    # 字面：分类依据是**该元素 computed font-family**（真实元素上取到的生效栈），
    # 不是 CSS 源码里的声明清单——所以往文件末尾塞死规则不影响它。
    # 环境有中文字体时，再用 canvas 实测校正一次，防止「声明是衬线、实际回落成无衬线」。
    head_font = raw.get("headFont") or ""
    body_font = raw.get("bodyFont") or ""
    serif_tokens = ("serif", "song", "mincho", "宋", "楷", "times", "georgia", "lora",
                    "garamond", "ming", "cormorant")
    sans_tokens = ("sans", "hei", "system-ui", "arial", "helvetica", "inter", "gothic",
                   "yahei", "pingfang", "lato", "roboto", "work sans")

    def family_of(stack: str) -> str:
        s = (stack or "").lower().replace("sans-serif", "\x00").replace("sans serif", "\x00")
        has_serif = any(tok in s for tok in serif_tokens)
        # 去掉 sans-serif 占位后再看 sans 关键词
        has_sans = any(tok in s.replace("\x00", "") for tok in sans_tokens) or "\x00" in s
        if has_serif and has_sans:
            return "混排"
        if has_serif:
            return "衬线"
        if has_sans:
            return "无衬线"
        return "未知"

    head_fam, body_fam = family_of(head_font), family_of(body_font)
    if head_fam == "未知" and body_fam == "未知":
        typeface = "无法判定"
    elif head_fam == body_fam or body_fam == "未知":
        typeface = head_fam if head_fam != "未知" else body_fam
    else:
        # 标题与正文不同族 → 混排
        typeface = "混排" if {head_fam, body_fam} <= {"衬线", "无衬线"} else (head_fam or body_fam)

    # 有中文字体时用实测核一下：声明为衬线但实测更接近无衬线 → 以实测为准
    k = raw.get("serifKinship")
    if k is not None:
        measured = "衬线" if k > 0.55 else "无衬线" if k < 0.45 else "混排"
        if measured != typeface and typeface != "混排":
            typeface = measured

    # 动效：真实在跑的动画/过渡
    if raw["anims"] >= 2 and raw["animMs"] >= 400:
        motion = "入场"
    elif raw["trans"] >= 3:
        motion = "过渡"
    else:
        motion = "静"

    return {
        "type": type_band, "ground": ground, "accent": accent,
        "radius": radius, "typeface": typeface, "motion": motion,
        "_raw": {
            "display_px": round(raw["displaySize"], 1),
            "body_px": round(raw["bodySize"], 1),
            "ratio": round(ratio, 2),
            "mean_light": round(light, 3),
            "body_bg": raw["bodyBg"],
            "accent_votes": {k2: round(v, 2) for k2, v in votes.items()},
            "radius_corners": dict(buckets),
            "head_font": raw["headFont"][:70],
            "body_font": raw["bodyFont"][:70],
            "head_family": head_fam, "body_family": body_fam,
            "can_tell_typeface": bool(raw.get("canTellTypeface")),
            "serif_kinship": None if k is None else round(k, 3),
            "transitions": raw["trans"], "animations": raw["anims"],
            "animation_ms": round(raw["animMs"]),
        },
    }


NODE_HARNESS = r"""
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

// playwright 可能装在脚本目录、cwd 或仓库根的 node_modules 里——逐个试，
// 别让「明明装了却报没装」把一次真检查降级成 SKIP。
const bases = JSON.parse(process.argv[6] || '[]');
let pw = null;
for (const b of bases) {
  try { pw = createRequire(b)('playwright'); break; } catch (e) { /* 试下一个 */ }
}
if (!pw) {
  try { pw = await import('playwright'); } catch (e) { /* 下面统一报错 */ }
}
if (!pw) { console.error('playwright not resolvable'); process.exit(3); }
const chromium = pw.chromium ?? pw.default?.chromium;

const jobs = JSON.parse(readFileSync(process.argv[2], 'utf8'));   // [{dir, shot?}]
const probeSrc = readFileSync(process.argv[3], 'utf8');
const outPath = process.argv[4];
const wantShots = process.argv[5] === 'shots';

// 启动参数刻意保守：容器里没有可用 GPU，ANGLE/Vulkan 初始化失败会让整个浏览器起不来。
// --disable-gpu + --disable-software-rasterizer 是唯一在无 GPU 沙箱里稳定工作的组合。
// 若环境提供了 CHROMIUM_PATH（如 @sparticuz/chromium 解出的二进制），就用它。
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
});
const result = {};
for (const job of jobs) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e).slice(0, 120)));
  try {
    await page.goto('file://' + resolve(job.dir, 'index.html'), { waitUntil: 'load', timeout: 25000 });
    await page.waitForTimeout(700);
    // 等字体落地：字体没下来时量到的字族会假性退化成 fallback
    await page.evaluate(() => document.fonts && document.fonts.ready).catch(() => {});
    await page.waitForTimeout(400);
    const probe = eval(probeSrc);
    result[job.dir] = await page.evaluate(probe);
    result[job.dir]._pageErrors = errors;
    if (wantShots && job.shot) {
      await page.screenshot({ path: job.shot });
    }
  } catch (err) {
    result[job.dir] = { _error: String(err).slice(0, 200) };
  }
  await ctx.close();
}
await browser.close();
writeFileSync(outPath, JSON.stringify(result, null, 1));
"""


def node_available() -> bool:
    return shutil.which("node") is not None


def load_playwright_ok(script_dir: Path) -> bool:
    """试一次 import；装不上就 SKIP，别让它变成一次看起来像 FAIL 的崩溃。"""
    # 逐行写，别拼成一行——闭合括号错位会让 node 直接语法错，被读成「没装」
    probe = "\n".join([
        "const { createRequire } = await import('node:module');",
        f"const bases = [{json.dumps(str(script_dir / 'noop.js'))}, "
        f"{json.dumps(str(Path.cwd() / 'noop.js'))}, "
        f"{json.dumps(str(script_dir.parent.parent.parent.parent / 'noop.js'))}];",
        "for (const b of bases) {",
        "  try { createRequire(b)('playwright'); console.log('OK'); process.exit(0); }",
        "  catch (e) { /* 试下一个 */ }",
        "}",
        "try { await import('playwright'); console.log('OK'); }",
        "catch (e) { console.log('NO'); }",
    ])
    try:
        out = subprocess.run(["node", "--input-type=module", "-e", probe],
                             capture_output=True, text=True, timeout=60)
        return "OK" in out.stdout
    except Exception:
        return False


def read_png_rgb_grid(path: Path, grid: int = 8) -> list[list[int]] | None:
    """把 PNG 缩成 grid×grid 的 RGB 均值网格。纯标准库（zlib），不依赖 Pillow。

    只支持 playwright 截图会产出的形态（8 位、RGB/RGBA、非隔行）；解不开就返回 None，
    由调用方记「跳过」——绝不猜一个距离出来。
    """
    import struct
    import zlib

    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None

    i, w, h, ct, idat = 8, 0, 0, 0, b""
    while i < len(data):
        (ln,) = struct.unpack(">I", data[i:i + 4])
        typ = data[i + 4:i + 8]
        chunk = data[i + 8:i + 8 + ln]
        i += 12 + ln
        if typ == b"IHDR":
            w, h, _bd, ct = struct.unpack(">IIBB", chunk[:10])
            if _bd != 8 or ct not in (2, 6):
                return None
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
    if not w or not h:
        return None

    try:
        raw = zlib.decompress(idat)
    except zlib.error:
        return None

    bpp = 4 if ct == 6 else 3
    stride = w * bpp
    grid_sum = [[[0, 0, 0, 0] for _ in range(grid)] for _ in range(grid)]
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        if pos >= len(raw):
            return None
        f = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        prev = line

        gy = min(grid - 1, y * grid // h)
        for gx in range(grid):
            x0 = gx * w // grid
            x1 = max(x0 + 1, (gx + 1) * w // grid)
            cell = grid_sum[gy][gx]
            for x in range(x0, min(x1, w), max(1, (x1 - x0) // 12)):
                o = x * bpp
                cell[0] += line[o]
                cell[1] += line[o + 1]
                cell[2] += line[o + 2]
                cell[3] += 1

    out: list[list[int]] = []
    for row in grid_sum:
        for c in row:
            n = c[3] or 1
            out.append([round(c[0] / n), round(c[1] / n), round(c[2] / n)])
    return out


def _dist(a, b) -> float:
    """两个色彩网格的欧氏距离（每个通道均值化，长度与网格大小无关）。"""
    pa = [c for px in a for c in px]
    pb = [c for px in b for c in px]
    n = len(pa)
    return round((sum((x - y) ** 2 for x, y in zip(pa, pb)) / n) ** 0.5, 1)


def find_corpus(root: Path) -> Path | None:
    """兄弟手册目录：向上找 doc/，且其中至少还有一本别的手册。"""
    for parent in [root.parent, *root.parent.parents][:8]:
        if parent.name == "doc" and parent.is_dir():
            return parent
        if (parent / "_data" / "handbooks.json").exists() and (parent / "doc").is_dir():
            return parent / "doc"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="视觉身份指纹比对（12d，渲染态）")
    ap.add_argument("dir")
    ap.add_argument("--corpus", help="兄弟手册所在目录（默认向上找 doc/）")
    ap.add_argument("--json")
    ap.add_argument("--shots", help="把参与比对的首页截图存到这个目录")
    ap.add_argument("--no-screen", action="store_true", help="跳过屏幕距离（省时间，但少一个判据）")
    ap.add_argument("--strict", action="store_true",
                    help="撞 ≥4 位以退出码 1 阻断。默认不阻断：阈值 4 对整库永不触发、"
                         "对新本约一半误报，不适合当闸门（见文件头口径说明）")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"[错误] 目录不存在：{root}", file=sys.stderr)
        return 2
    if not (root / "index.html").exists():
        print(f"[错误] {root} 下没有 index.html（12d 比的是首页的视觉身份）", file=sys.stderr)
        return 2

    corpus = Path(args.corpus).resolve() if args.corpus else find_corpus(root)
    if not (corpus and corpus.is_dir()):
        print("结果：SKIP —— 没有兄弟手册可比（不是 PASS）")
        print("      语料目录用 --corpus 指定；独立安装 skill 时没有语料属正常，写进「已知限制」。")
        return 2

    script_dir = Path(__file__).resolve().parent

    # ---- 依赖闸门：没有浏览器就 SKIP，绝不回退到读源码 ----
    if not node_available():
        print("结果：SKIP —— 环境无 node（渲染态测量跑不起来，不是 PASS）")
        print("      12d 已改为读渲染值；回退到读 CSS 源码会让「幽灵规则」重新生效，所以不提供静态兜底。")
        return 2
    if not load_playwright_ok(script_dir):
        print("结果：SKIP —— playwright 未安装（渲染态测量跑不起来，不是 PASS）")
        print("      npm i -D playwright && npx playwright install chromium")
        return 2

    peers = [d for d in sorted(corpus.iterdir())
             if d.is_dir() and d.resolve() != root and not d.name.startswith((".", "_"))
             and d.name != "audits" and (d / "index.html").exists()]
    if not peers:
        print("结果：SKIP —— 语料目录里没有别的含 index.html 的手册（不是 PASS）")
        return 2

    shot_dir = Path(args.shots).resolve() if args.shots else None
    if shot_dir:
        shot_dir.mkdir(parents=True, exist_ok=True)

    targets = [(root, shot_dir / f"{root.name}.png" if shot_dir else None)]
    targets += [(p, shot_dir / f"{p.name}.png" if shot_dir else None) for p in peers]
    jobs = [{"dir": str(d), "shot": str(s) if s else None} for d, s in targets]

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        harness = Path(td) / "harness.mjs"
        harness.write_text(NODE_HARNESS, encoding="utf-8")
        jobs_path = Path(td) / "jobs.json"
        jobs_path.write_text(json.dumps(jobs), encoding="utf-8")
        probe_path = Path(td) / "probe.js"
        probe_path.write_text(PROBE_JS, encoding="utf-8")
        out_path = Path(td) / "out.json"
        # harness 要能 import playwright：把它放到能解析到 node_modules 的位置
        candidates = [script_dir, Path.cwd(), root.parent, root.parent.parent]
        run_dir = next((c for c in candidates if (c / "node_modules" / "playwright").exists()), Path.cwd())
        bases = [str(script_dir / "noop.js"), str(Path.cwd() / "noop.js")] + [
            str(c / "noop.js") for c in candidates]
        cmd = ["node", str(harness), str(jobs_path), str(probe_path), str(out_path),
               "shots" if shot_dir else "noshots", json.dumps(bases)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900, cwd=run_dir)
        if not out_path.exists():
            print("结果：SKIP —— 渲染测量失败（不是 PASS）")
            print((proc.stderr or proc.stdout)[-800:])
            return 2
        raw = json.loads(out_path.read_text(encoding="utf-8"))

    mine_raw = raw.get(str(root))
    if not mine_raw or "_error" in (mine_raw or {}):
        print("结果：SKIP —— 本手册渲染失败（不是 PASS）")
        print((mine_raw or {}).get("_error", ""))
        return 2
    mine = bucket_axis(mine_raw)

    peer_fps: list[tuple[str, dict, dict]] = []
    for p in peers:
        r = raw.get(str(p))
        if not r or "_error" in r:
            continue
        peer_fps.append((p.name, bucket_axis(r), r))
    if not peer_fps:
        print("结果：SKIP —— 兄弟手册全部渲染失败（不是 PASS）")
        return 2

    print("=" * 72)
    print(f"视觉身份指纹（渲染态）  {root.name}")
    print("=" * 72)
    labels = {k: label for label, k, _ in AXES}
    for label, key, meaning in AXES:
        extra = ""
        raw_i = mine["_raw"]
        if key == "type":
            extra = f"  h1 {raw_i['display_px']}px ÷ 正文 {raw_i['body_px']}px = {raw_i['ratio']}×"
        elif key == "ground":
            extra = f"  合成底色 rgb{tuple(raw_i['body_bg'])} 亮度 {raw_i['mean_light']}"
        elif key == "accent":
            extra = f"  投票 {raw_i['accent_votes']}"
        elif key == "typeface":
            extra = f"  标题「{raw_i['head_font']}」→ 衬线接近度 {raw_i['serif_kinship']}"
        elif key == "motion":
            extra = f"  实际过渡 {raw_i['transitions']} 处 · 动画 {raw_i['animations']} 段（最长 {raw_i['animation_ms']}ms）"
        print(f"  {label}  {mine[key]:<6} ← {meaning}{extra}")

    # 撞位只在「两边都判得出」的位上算。无法判定的取值（"无法判定"/"未知"/"无"）
    # 一旦参与比较，就会把「双方都测不出来」算成「双方一样」——这是把仪器缺陷
    # 记账成手册缺陷，比漏报更坏。这一条在渲染态尤其重要：没有中文字体的环境
    # 会让字面全体退化成「无法判定」。
    UNDECIDABLE = {"无法判定", "未知", "无", ""}

    def decidable(v: str) -> bool:
        return v not in UNDECIDABLE

    rows, worst = [], (0, "", [])
    undecidable: list[str] = []
    for name, fp, _ in peer_fps:
        hits, skipped = [], []
        for _, k, _ in AXES:
            if not (decidable(fp[k]) and decidable(mine[k])):
                skipped.append(labels[k])
            elif fp[k] == mine[k]:
                hits.append(labels[k])
        if skipped:
            undecidable.append(f"{name}:{','.join(skipped)}")
        rows.append((len(hits), name, hits))
        if len(hits) > worst[0]:
            worst = (len(hits), name, hits)
    rows.sort(reverse=True)
    total_decidable = sum(1 for _, k, _ in AXES if decidable(mine[k]))

    print("-" * 72)
    print(f"  与兄弟手册的撞位（同一识别位上取值相同；本手册可判 {total_decidable}/{len(AXES)} 位）")
    if undecidable:
        print(f"  ⚠ 下列识别位因环境/实现无法判定，已从撞位里剔除（不记 PASS 也不记 FAIL）："
              f"{'；'.join(undecidable[:4])}")
    for n, name, hits in rows:
        mark = "✗" if n >= FAIL_HITS else "!" if n == WARN_HITS else "✓"
        print(f"  {mark} {n}/6  {name:<22} {'、'.join(hits) if hits else '（全不同）'}")

    fail_rows = [r for r in rows if r[0] >= FAIL_HITS]
    warn_rows = [r for r in rows if r[0] == WARN_HITS]

    # ---- 屏幕距离：六位看不见的东西在这里 ----
    screen: list[tuple[float, str]] = []
    if shot_dir and not args.no_screen:
        mine_grid = read_png_rgb_grid(shot_dir / f"{root.name}.png")
        if mine_grid:
            for name, _, _ in peer_fps:
                fp = shot_dir / f"{name}.png"
                peer_grid = read_png_rgb_grid(fp) if fp.exists() else None
                if peer_grid:
                    screen.append((_dist(mine_grid, peer_grid), name))
            screen.sort()
            if screen:
                print("-" * 72)
                print("  屏幕距离（首页 1440×900 → 8×8 RGB 网格；越小越像）")
                for d, name in screen[:4]:
                    print(f"       {d:6.1f}  {name}")
                print("       ↑ 这一列看的是六位看不见的东西：字体是否同构、骨架是否同构、")
                print("         留白密度与装饰语言。它不参与 PASS/FAIL，但和撞位一起读才有意义。")
        else:
            print("-" * 72)
            print("  （截图解析失败 → 屏幕距离跳过；判「像不像」就只剩并排肉眼看）")

    print("-" * 72)
    # 措辞刻意不用 PASS/FAIL：这是提示项，不是闸门。
    # 用了 PASS/FAIL 就会有人把它当验收结论，而阈值 4 对整库永不触发、对新本约一半误报。
    if fail_rows:
        n, name, hits = fail_rows[0]
        print(f"提示：高度相似 —— 与 {name} 撞 {n}/6 位（{'、'.join(hits)}）")
        print(f"      撞 ≥{FAIL_HITS} 位记为「高度相似」，但**不阻断交付**（要阻断加 --strict）。")
        print("      先看屏幕距离：若同时很近，两本并排看首屏；若屏幕距离远，说明六位读不出差别不代表长得像。")
        print("      改法在 references/visual-theme-factory.md 第 2 节（换隐喻来源）与第 6 节（C2/C7/C10）。")
        print("      只换类名、只改断点数值不含修复；**只把数字改到不撞、不换隐喻来源，也不算修复**（C10）。")
    elif warn_rows:
        n, name, hits = warn_rows[0]
        print(f"提示：值得并排看 —— 与 {name} 撞 {n}/6 位（{'、'.join(hits)}）")
        print("      两本并排仍可区分，但下一本如果也落在同一组取值上，三本就同质了。")
    else:
        print(f"提示：无相似 —— 最像的一本撞 {worst[0]}/6 位"
              + (f"（{worst[1]}：{'、'.join(worst[2])}）" if worst[1] else ""))
        print("      撞位低不等于「视觉合格」：它只说明这六位数不一样。像不像仍要并排看截图。")
    if screen and screen[0][0] < 60:
        print(f"      注意：屏幕距离最近的是 {screen[0][1]}（{screen[0][0]}）——"
              "六位判不出来但屏幕很像时，按「换隐喻」处理，别按「撞位够少」处理。")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "dir": str(root), "mode": "rendered", "fingerprint": mine,
            "thresholds": {"fail": FAIL_HITS, "warn": WARN_HITS},
            "decidable_axes": total_decidable,
            "undecidable": undecidable,
            "peers": [{"name": name, "hits": n, "same": hits} for n, name, hits in rows],
            "screen_distance": [{"name": name, "distance": d} for d, name in screen],
            # 不再叫 status：它是提示等级，不是验收结论。
            # 用 signal 命名，避免下游脚本把 "WARN" 当成「接近失败」读反。
            "signal": ("similar" if fail_rows else "worth-pairing" if warn_rows else "distinct"),
            "advisory": True,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入 {args.json}")

    if args.strict and fail_rows:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
