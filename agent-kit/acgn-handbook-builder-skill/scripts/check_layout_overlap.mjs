#!/usr/bin/env node
/**
 * 整体重合度检查：8 本手册之间「有没有一对长得太像」，而不是「两两必须不同」。
 *
 * ## 为什么改口径
 *
 * 12d 原来的判据是「与任一本撞 ≥4/6 位 → FAIL」。实测这条不可能被满足：
 *
 *   · 8 本要两两不同，至少要 8 种取值组合；
 *   · 而 6 位里 4 位退化成常量（接地 7/8 浅、动效 7/8 过渡、字号与圆角各只有 2 种），
 *     只剩主色与字面 2 位有效，2 位 × 3 种 = 9 种组合——8 本已经用掉 8 种，容量见底。
 *
 * 也就是说「两两必不同」是个容量上做不到的要求，逼出来的只会是「把数字改一改」。
 * 真正该问的是：**有没有哪两本整体重合度过高**（同构且同脸），有就改那一对。
 *
 * ## 判据怎么来（全部来自实测，没有一个是拍的）
 *
 * 校准实验（对同一页做五档幅度递增改动 + 逐对肉眼核对）得到三条教训：
 *
 *   1. 首屏截图的 8×8 RGB 网格欧氏距离**不能当主判据**。它把 maoyuu ↔ moyashimon
 *      （羊皮纸加红框 vs 绿顶栏居中构图）判成「最像」，因为 7 本都是浅底，
 *      网格被底色主导，量的是「底色像不像」。
 *   2. 只量 `backgroundColor` 会漏掉写在 `background-image`（渐变）里的色块——
 *      8 本的 hero 底色几乎全在渐变里，只量前者会把差别全抹平（实测 8 本都被判「裸排版」）。
 *   3. 真正区分「同构但不同脸」的是**首屏的几个证据**：h1 字号量级、首屏有没有大面积图形、
 *      色块覆盖率、hero 形态。cells ↔ planet-es 两次都被判很像，直到加上 h1 字号与图形才分开。
 *
 * ## 输出什么
 *
 *   · 每本 8 条轴的取值（离散化后），逐轴打印 8 本的分布——**判别力可见**，退化轴会点出来。
 *   · 28 对的「重合轴数 / 可判轴数」，按重合度排序。
 *   · 只把**重合度 ≥ 阈值**的对列为「需要处理」，并给出重的是哪几条轴。
 *
 * 阈值默认 0.75（8 轴里撞 6 轴）。这个数字不是拍的：语料里 6/8 那一对（cells ↔ planet-es）
 * 经肉眼核对确实最像，5/8 的几对都还能一眼分开——阈值落在 5/8 与 6/8 之间才有区分意义。
 *
 * 用法：
 *   node check_layout_overlap.mjs <corpus-dir> [--json out.json] [--threshold 0.75] [--ledger]
 *
 * 退出码：0 = 无过度重合 / 1 = 有（提示项，不阻断交付时由调用方决定）/ 2 = 环境或语料不可用
 */

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

async function loadPlaywright(root) {
  const candidates = [
    import.meta.url,
    pathToFileURL(path.join(process.cwd(), 'noop.js')).href,
    pathToFileURL(path.join(root, 'noop.js')).href,
    pathToFileURL(path.join(root, '..', 'noop.js')).href,
  ];
  for (const base of candidates) {
    try { return createRequire(base)('playwright'); } catch { /* next */ }
  }
  try { return await import('playwright'); } catch { return null; }
}

const argv = process.argv.slice(2);
const arg = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const DOC = argv.find((a) => !a.startsWith('--') && !argv[argv.indexOf(a) - 1]?.startsWith('--')) || 'doc';
const JSON_OUT = arg('--json', null);
const THRESH = parseFloat(arg('--threshold', '0.75'));
const CORPUS = path.resolve(arg('--corpus', null) || DOC);
const FONT_CSS = process.env.CJK_FONT_CSS || '';
const hasFonts = Boolean(FONT_CSS && fs.existsSync(FONT_CSS));

const measure = () => {
  const VW = innerWidth, VH = innerHeight;
  const R = (el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; };
  const vis = (el) => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 8 && r.height > 8;
  };
  const lumOf = (rgb) => {
    const m = (rgb || '').match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)/);
    return m ? (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255 : null;
  };

  // ① 目录方位
  let navPos = 'none', navArea = 0;
  for (const el of [...document.querySelectorAll('nav, aside, [class*="rail"], [class*="sidebar"]')].filter(vis)) {
    const r = R(el); if (r.h < 80) continue;
    // 必须是「目录」：至少 3 个链接。装饰性的侧边（如 moyashimon 的标本脊线，
    // 48×306px、零链接）不该被算成侧栏导航——这是被实测抓到的假阳性。
    if (el.querySelectorAll('a[href]').length < 3) continue;
    const isLeft = r.x < VW * 0.12 && r.h > r.w && r.w < VW * 0.45;
    const isRight = r.x + r.w > VW * 0.88 && r.h > r.w && r.w < VW * 0.45;
    const isTop = r.y < VH * 0.28 && r.h < VH * 0.3 && r.w > VW * 0.6;
    const area = r.w * r.h;
    if ((isLeft || isRight || isTop) && area > navArea) {
      navArea = area;
      // 只记 left/right/top 太粗：cells-at-work 是「左侧常驻索引栏（260×6401px）」
      // 与 orb 的「右上浮动目录面板（214×358px）」会被归成同一类，
      // 但前者是骨架、后者是个控件。按「是否纵向贯穿页面」分开。
      const tall = r.h > VH;                     // 贯穿整页的侧栏
      navPos = isLeft ? (tall ? 'left-rail' : 'left-float')
             : isRight ? (tall ? 'right-rail' : 'right-float')
             : 'top';
    }
  }

  // ② 正文容器宽度占比
  let contentW = 0;
  for (const el of [...document.querySelectorAll('main, [class*="container"], [class*="shell"], [class*="wrap"]')].filter(vis)) {
    const r = R(el); if (r.h > VH * 0.5 && r.w > contentW) contentW = r.w;
  }

  // ③ 首屏并排主区块数
  const blocks = [...document.querySelectorAll('section, article, aside, main, nav, div')]
    .filter(vis).map(R)
    .filter((r) => r.y < VH * 0.9 && r.w > VW * 0.15 && r.h > 200);
  const xs = [];
  for (const r of blocks.slice().sort((a, b) => a.w - b.w)) {
    if (!xs.some((x) => Math.abs(x - r.x) < VW * 0.08)) xs.push(r.x);
  }
  const columns = Math.min(xs.length, 4);

  // ④ 首屏色块：注意必须看 background-image（渐变），只看 backgroundColor 会全判成裸排版
  const pageBg = getComputedStyle(document.body).backgroundColor;
  const painted = [];
  for (const el of document.querySelectorAll('section, article, aside, main, header, div')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    // opacity 0 的全屏遮罩不是「色块」
    if (parseFloat(cs.opacity || '1') < 0.1) continue;
    if (el.getAttribute('aria-hidden') === 'true') continue;
    const r = R(el);
    if (r.w < VW * 0.25 || r.h < 120) continue;
    if (r.top > VH || r.bottom < 0) continue;
    const hasBg = cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== pageBg;
    const hasImg = cs.backgroundImage && cs.backgroundImage !== 'none';
    if (!hasBg && !hasImg) continue;
    const visH = Math.max(0, Math.min(r.bottom, VH) - Math.max(r.top, 0));
    painted.push({ area: (Math.min(r.w, VW) * visH) / (VW * VH), img: hasImg });
  }
  painted.sort((a, b) => b.area - a.area);
  const coveredRatio = +Math.min(1, painted.reduce((s, c) => s + c.area, 0) / 3).toFixed(3);
  const big = painted[0] || null;
  let heroShape = '裸排版';
  if (big) {
    const full = big.area > 0.45;
    heroShape = full ? (big.img ? '满幅渐变' : '满幅色带') : (big.img ? '局部渐变' : '局部卡片');
  }

  // ⑤ 首屏明暗（5×5 DOM 采样，取中位数）
  const lums = [];
  for (let iy = 1; iy <= 5; iy++) {
    for (let ix = 1; ix <= 5; ix++) {
      // 采样点常落在文字元素上，其 backgroundColor 是透明的；必须沿祖先链找第一个不透明底色，
      // 否则整页会被判成「深」（曾经的实际 bug：8 本里 7 本被判深色）
      let node = document.elementFromPoint((VW * ix) / 6, (VH * iy) / 6);
      let hops = 0;
      while (node && hops++ < 8) {
        const bg = getComputedStyle(node).backgroundColor;
        const m = bg.match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
        if (m && (m[4] === undefined || parseFloat(m[4]) >= 0.5)) {
          lums.push((0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255);
          break;
        }
        // 透明的 backgroundColor 不代表「这一层没有颜色」：深色 hero 的底色常常
        // 写在 background-image 的渐变里（shinsekai 的 .hero 就是这样，
        // backgroundColor 是 rgba(0,0,0,0)，深藏青全在 radial-gradient 中）。
        // 只认 backgroundColor 会让祖先链一路跳到 body 的浅纸色，
        // 把整块深色首屏量成「浅」——和 hero 形态那条轴踩过的是同一类坑。
        // 这里退一步：本层有渐变就用渐变里出现的最暗色当本层颜色。
        if (m && m[4] !== undefined && parseFloat(m[4]) < 0.5) {
          const bi = getComputedStyle(node).backgroundImage;
          if (bi && bi !== 'none') {
            const rgbs = [...bi.matchAll(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/g)]
              .filter((g) => g[4] === undefined || parseFloat(g[4]) >= 0.6)
              .map((g) => (0.2126 * g[1] + 0.7152 * g[2] + 0.0722 * g[3]) / 255);
            if (rgbs.length) { lums.push(Math.min(...rgbs)); break; }
          }
        }
        node = node.parentElement;
      }
    }
  }
  lums.sort((a, b) => a - b);
  const firstScreenLum = lums.length ? +lums[Math.floor(lums.length / 2)].toFixed(3) : null;
  // 首屏最暗处：与「中位亮度」是两个不同证据。
  // nausicaa（全浅页面）与 shinsekai-yori（顶部深色色带 + 下方浅内容）中位亮度都接近，
  // 但前者首屏没有深色块、后者有——只看中位数会把这一对判成很像（实测就是这样）。
  const darkestPatch = lums.length ? +lums[0].toFixed(3) : null;
  // 亮度极差：区分「单色页」与「两极页」。同上，是被实测逼出来的一个量。
  const lumSpread = lums.length ? +(lums[lums.length - 1] - lums[0]).toFixed(3) : null;

  // ⑥ h1 字号量级 —— 这一条是分开 cells ↔ planet-es 的关键
  const h1 = document.querySelector('h1');
  const h1Size = h1 ? Math.round(parseFloat(getComputedStyle(h1).fontSize)) : null;

  // ⑦ 首屏是否有大面积图形（图 / SVG / canvas）
  const hasVisual = !![...document.querySelectorAll('svg, canvas, img, [class*="diagram"], [class*="figure"]')]
    .find((el) => { const r = el.getBoundingClientRect(); return r.top < VH && r.width > 150 && r.height > 150; });

  // ⑧ hero 内容是否居中（居中 hero vs 左对齐 hero）
  const h1Align = h1 ? getComputedStyle(h1).textAlign : null;

  // ⑨ 次级网格是否分档（bento 混排 vs 等尺寸卡片）
  // 前 8 条全在量首屏。这个盲区是实测暴露的：moyashimon 用 5 档尺寸的 bento
  // （xl/l/m/s/xs，12 栏网格），但它的网格在 y≈1000px 以下，首屏一条轴都量不到，
  // 于是它和 shokugeki（10 张等尺寸 arc-card）被判成同构 —— 其实次级结构完全不同。
  // 判据：取首屏之下、底部之前的中段区域，收集「容器内的直接子块」，
  // 算它们的面积离散度。面积差异大 = 分档混排；几乎相等 = 等尺寸。
  const gridShape = (() => {
    const boxes = [];
    for (const el of document.querySelectorAll('*')) {
      const cs = getComputedStyle(el);
      if (!/grid|flex/.test(cs.display)) continue;
      const kids = [...el.children].filter((k) => {
        const r = k.getBoundingClientRect();
        return r.width > 60 && r.height > 40;
      });
      if (kids.length < 4) continue;                       // 至少 4 块才算网格
      const parentRect = el.getBoundingClientRect();
      if (parentRect.top < VH * 0.8) continue;             // 要首屏之下
      // 用「面积离散度」而不是「(宽,高) 分桶」。
      // 分桶法踩过坑：20px 粒度下，等尺寸卡片渲染成 378×126 vs 378×106 会分成两桶，
      // 把 shokugeki / orb 的等尺寸网格误判成「分档混排」，moyashimon 的真差别反而被淹没。
      // 面积是连续量，等尺寸网格的面积离散度接近 0，真正的 bento 混排才会拉大。
      // 大块 / 小块面积比 >2 才算「分档」，对应视觉上真能看出主次。
      const areas = kids.map((k) => { const r = k.getBoundingClientRect(); return r.width * r.height; });
      const sorted = [...areas].sort((a, b) => a - b);
      const ratioMax = sorted.length >= 4 ? sorted[sorted.length - 1] / sorted[0] : 1;
      // 档数按「相对最小块的倍数」算，不按相邻比值。
      // 相邻比值踩过坑：moyashimon 的真实面积是
      // [65,65,65,91,91,107,107,107,107,227,227,250,282]（单位千 px²，5 档、差 4.32 倍），
      // 但 65→91 只有 1.4 倍、91→107 只有 1.18 倍，被相邻比值判成「2 档」，
      // 等于把明摆着的 bento 混排看成了等尺寸。
      const tiers = new Set(sorted.map((a) => Math.max(1, Math.round(a / sorted[0])))).size;
      boxes.push({ n: kids.length, tiers: Math.min(tiers, 6), ratioMax: +ratioMax.toFixed(2) });
    }
    return boxes;
  })();
  const biggestGrid = gridShape.sort((a, b) => b.n - a.n)[0] || null;

  // ⑩ 页面基底明度 vs 首屏明度 → 判断「整页深 / 整页浅 / 画框 / 全幅深首屏」
  // 这一条是被 orb ↔ shinsekai 逼出来的。两者六条轴都撞，但肉眼差别极大：
  // orb 整页每一段基底都是 0.15（全深），shinsekai 是「深顶栏 + 深首屏 → 米黄纸正文
  // → 深页脚」的画框结构。差别在「深色是铺满还是包边」，而不在任何单段的明暗。
  // 只量首屏看不出这个区别——这正是旧 9 条轴的盲区。
  const sections = [...document.querySelectorAll('main > section, main > article, main > div')]
    .map((el) => {
      const r = R(el);
      if (r.h < 80) return null;
      let node = el, hops = 0, lum = null;
      while (node && hops++ < 10) {
        const cs = getComputedStyle(node);
        const m = cs.backgroundColor.match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
        if (m && (m[4] === undefined || parseFloat(m[4]) >= 0.5)) {
          lum = (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255;
          break;
        }
        if (m && m[4] !== undefined && parseFloat(m[4]) < 0.5) {
          const bi = cs.backgroundImage;
          if (bi && bi !== 'none') {
            const rgbs = [...bi.matchAll(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/g)]
              .filter((g) => g[4] === undefined || parseFloat(g[4]) >= 0.6)
              .map((g) => (0.2126 * g[1] + 0.7152 * g[2] + 0.0722 * g[3]) / 255);
            if (rgbs.length) { lum = Math.min(...rgbs); break; }
          }
        }
        node = node.parentElement;
      }
      return lum === null ? null : { h: r.h, lum };
    })
    .filter(Boolean);
  const totalH = sections.reduce((s, x) => s + x.h, 0) || 1;
  const darkH = sections.filter((x) => x.lum < 0.5).reduce((s, x) => s + x.h, 0);
  const darkFrac = +(darkH / totalH).toFixed(3);
  const heroLum = firstScreenLum;
  const heroIsDark = heroLum !== null && heroLum < 0.5;

  // ⑪ 首屏阅读密度：首屏有没有「成段的正文」，还是只有标题+副题+指标。
  // 这一条分开 cells ↔ moyashimon：两者骨架确实像（左侧索引 + 三栏 + bento 卡），
  // 但 cells 首屏有 3 栏摘要长文（301 字 / 13 行），moyashimon 首屏是封面构图
  // （472 字散在副题与标签里，但几乎没有成段正文）。
  // 量法用「首个 ≥60 字的段落块数」，比数字数稳——数字会被标签和元信息虚高。
  const VH0 = VH;
  const paraBlocks = [...document.querySelectorAll('p, li, dd')].filter((el) => {
    const r = el.getBoundingClientRect();
    if (r.top < 0 || r.top > VH0 || r.height < 20) return false;
    const txt = el.textContent.trim();
    if (txt.length < 60) return false;
    // 排除把整页文字都包住的外层容器（它们不是「一段」
    return el.querySelectorAll('p, li, dd').length === 0;
  }).length;

  return {
    navPos, contentRatio: +(contentW / VW).toFixed(3), columns, heroShape,
    paraBlocks,
    coveredRatio, firstScreenLum, darkestPatch, lumSpread, h1Size, hasVisual,
    h1Align: h1Align === 'center' ? 'center' : 'start',
    gridTiers: biggestGrid ? biggestGrid.tiers : 0,
    gridRatio: biggestGrid ? biggestGrid.ratioMax : 0,
    darkFrac, heroIsDark,
  };
};

// 离散化：阈值全部来自上面的实测分布，不取整数好记的值
// 视觉可见性：这是反复踩坑才抽出来的一个判据。
// 已抓到的三个假阳性，都属于「DOM 里在、但用户在首屏上根本看不见」：
//   1. shinsekai 的 .nav-drawer-overlay / .toc-overlay：关闭态是 opacity:0 的
//      全屏遮罩（1440×900），被算成「首屏满幅色带」，hero 形态直接判错；
//   2. moyashimon 的标本脊线：一个 aria-hidden 的纯装饰竖排编号，被当成左侧目录；
//   3. 文字元素：backgroundColor 恒为透明，沿祖先链回溯才能拿到真底色。
// 判据：display:none / visibility:hidden / opacity < 0.1 / aria-hidden 的纯装饰，
// 一律不算「版面结构」——它们可以存在，但不能参与重合度计算。
const visualVisible = (el) => {
  let node = el;
  for (let i = 0; i < 6 && node; i++) {
    const cs = getComputedStyle(node);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    if (parseFloat(cs.opacity || '1') < 0.1) return false;
    node = node.parentElement;
  }
  if (el.getAttribute('aria-hidden') === 'true' && !el.querySelector('h1,h2,img,svg,canvas')) return false;
  return true;
};

// ─────────────────────────────────────────────────────────────────────────────
// 废弃方案台账（REJECTED）
//
// 为什么写在代码里而不是只写进文档：文档会被跳过，代码每次运行都会打印。
// 这一栏记录「试过、确认不可用」的东西，以及**不可用的原因**——原因是关键，
// 否则下一个人（或下一轮的我）会换个写法重试，然后再失败一次。
// 每条都对应一次实测，不是猜测。
// ─────────────────────────────────────────────────────────────────────────────
const REJECTED = [
  {
    id: 'screen-distance',
    what: '用首屏 8×8 像素网格距离（RGB 均方差）当视觉身份主判据',
    why: '对「只改数字」几乎无感，且在真实语料上判反',
    evidence: '校准实验五档改动：只改圆角 → 距离 1.00（噪声级）、主色微调 0.10、'
      + '换皮肤 151.8、换布局 185.7。语料上把 maoyuu↔moyashimon（羊皮纸红框 vs 绿顶栏居中）'
      + '判成最像的一对（38.5，全库最小），因为 7 本浅底、网格被底色主导。',
    replacedBy: '9→12 条 DOM 版面轴',
  },
  {
    id: 'six-slot-collision',
    what: '「与任一本撞 ≥4/6 个识别位 → FAIL」',
    why: '容量上不可能满足，不是阈值问题',
    evidence: '6 位里 4 位退化成常量（接地 7/8 浅、动效 7/8 过渡、字号与圆角各 2 种），'
      + '只剩主色与字面 2 位有效；2 位 × 3 种 = 9 种组合要装 8 本，见底。',
    replacedBy: '整体重合度（加权）',
  },
  {
    id: 'read-density',
    what: '「首屏有成段正文 vs 只有标题与指标」作为一条轴（首屏密度）',
    why: '没有区分力：8 本全部 ≥2 段',
    evidence: '真值 2/4/2/3（cells/orb/shinsekai/moyashimon），阈值定在哪里都只能'
      + '分成「全部 A」或「只有一本 B」。保留测量，但确认为退化轴。',
    replacedBy: null,
  },
  {
    id: 'color-only-diff',
    what: '只改主色/色值来拉开视觉身份',
    why: '版面判据对此完全无感，且不算真修复',
    evidence: '负向测试两次：3 本同骨架只改金/紫、深蓝/深绿 → 3 对全 100%；'
      + '2 本只改 3 个色值（深蓝/米黄/橙）→ 仍 100%。',
    replacedBy: '换隐喻来源（visual-theme-factory.md 第 2 节）',
  },
  {
    id: 'opacity-overlay',
    what: '把 DOM 里存在的元素都当作「版面结构」',
    why: '关闭态的遮罩、纯装饰元素会制造假阳性',
    evidence: 'shinsekai 的 .nav-drawer-overlay / .toc-overlay 是 opacity:0 的全屏遮罩'
      + '（1440×900），被算成「首屏满幅色带」，hero 形态直接判错；'
      + 'moyashimon 的标本脊线（aria-hidden 装饰）被当成左侧目录。',
    replacedBy: 'visualVisible()：display / visibility / opacity<0.1 / aria-hidden 纯装饰一律不算',
  },
  {
    id: 'binary-darkness',
    what: '把明暗压成「深 / 浅」二元（按中位亮度 <0.5 切）',
    why: '把三种完全不同的页面压成同一类',
    evidence: '实测首屏中位/极差：orb 0.15/0.06（整页一色）、'
      + 'planet-es 0.22/0.90（深栏+浅面板两极）、shinsekai 0.11/0.74（深首屏+浅正文）、'
      + 'cells 1.00/0.06（接近纯白）。orb 与 shinsekai 都被标成「深」，'
      + '但一个全深、一个深浅各半。极差才是区分「单色页 / 两极页」的量。',
    replacedBy: '亮度剖面四档：近纯深 / 近纯浅 / 两极(深主浅辅) / 两极(浅主深辅) / 中间调',
  },
  {
    id: 'weighted-sum',
    what: '把各轴加权求和当作综合分（相同轴权重和 / 可用轴权重和）',
    why: '两个方向同时出错：强信号被摊薄，弱轴堆分虚高',
    evidence: 'cells ↔ moyashimon 都有「左侧索引 + 三栏 + bento 卡」，一眼像，'
      + '却因配色与标题量级不同被压到 52%；'
      + 'maoyuu ↔ moyashimon 靠七条里五条弱轴撑到 62%，一条骨架级证据都没有。'
      + '改成两段式后又暴露出第二层错误：nausicaa ↔ shokugeki 81%，'
      + '骨架 3/4 全是「都没侧栏 / 都两栏 / 都浅底」这类**缺席证据**，'
      + '而真正决定观感的 hero形态 一深一浅却没被计入否决。',
    replacedBy: '两段式：构成型骨架 × 0.6 + 底色 × 0.25 + hero形态 单列 × 0.15',
  },
  {
    id: 'bgcolor-only',
    what: '用 backgroundColor 判断色块与明暗',
    why: '底色常写在 background-image 的渐变里，backgroundColor 是透明的',
    evidence: 'moyashimon 的 hero 底色全在渐变里，8 本一度全被判「裸排版」；'
      + 'shinsekai 的 .hero 深藏青同理，25 个采样点全读成 0.85（浅），'
      + '把整块深色首屏量成浅色。',
    replacedBy: '同时看 backgroundImage，取渐变里出现的最暗色',
  },
];

const bucket = (m) => {
  const t = (v, lo, hi) => (v <= lo ? 'low' : v >= hi ? 'high' : 'mid');
  return {
    目录方位: m.navPos,
    版心: t(m.contentRatio, 0.7, 0.92),
    首屏栏数: m.columns <= 1 ? '1' : m.columns === 2 ? '2' : '3+',
    hero形态: m.heroShape,
    // 亮度剖面：原来只按中位数 <0.5 一刀切成深/浅，把三种完全不同的页面压成同一类。
    // 实测（首屏 5×5 采样）：
    //   orb        中位 0.15 极差 0.06  → 整页一个亮度
    //   planet-es  中位 0.22 极差 0.90  → 深栏与浅面板两极对撞
    //   shinsekai  中位 0.11 极差 0.74  → 深首屏 + 浅正文
    //   shokugeki  中位 0.96 极差 0.86  → 浅底 + 深 hero
    //   cells      中位 1.00 极差 0.06  → 接近纯白
    // orb 与 shinsekai 都被旧判据标成「深」，可一个全深、一个深浅各半。
    // 极差才是真信息：它区分「单色页」与「两极页」。
    明暗: (() => {
      const mid = m.firstScreenLum, spread = m.lumSpread;
      if (mid === null) return '未知';
      const dark = mid < 0.45, light = mid > 0.6;
      if (spread !== null && spread >= 0.5) return dark ? '两极(深主浅辅)' : light ? '两极(浅主深辅)' : '两极(均等)';
      return dark ? '近纯深' : light ? '近纯浅' : '中间调';
    })(),
    深色块: m.darkestPatch !== null && m.darkestPatch < 0.35 ? '有' : '无',
    标题量级: m.h1Size === null ? '无' : m.h1Size < 40 ? '小(<40)' : m.h1Size < 70 ? '中(40-70)' : '大(≥70)',
    首屏图形: m.hasVisual ? '有' : '无',
    标题对齐: m.h1Align,
    首屏密度: m.paraBlocks >= 2 ? '有正文' : '仅标题与指标',
    页面基底: m.darkFrac === null ? '未知'
      : m.darkFrac >= 0.75 ? '全深'
      : m.darkFrac <= 0.2 ? (m.heroIsDark ? '深首屏+浅正文' : '全浅')
      : '画框(两端深)',
    次级网格: m.gridTiers === 0 ? '无网格'
      : m.gridTiers >= 3 ? '分档混排(≥3)'
      : m.gridTiers === 2 ? '两档'
      : '等尺寸',
  };
};

const AXES = ['目录方位', '版心', '首屏栏数', 'hero形态', '明暗', '深色块', '标题量级', '首屏图形', '标题对齐', '次级网格', '页面基底', '首屏密度'];

// 轴权重：按「第一眼能看见的先后」排，不按实现难度排。
// 理由来自实测而非直觉：把 moyashimon 首屏从居中封面改成左对齐记录单内页时，
// 真正起作用的是标题对齐 / 首屏栏数 / hero 形态（一眼看出构图变了）；
// 而「深色块（首屏最暗处 <0.35）」这种轴在 5/8 与 3/8 之间几乎不动——
// 一片深色里有没有更暗的一点，人眼根本不当作结构差异。
// 所以：骨架级 3、构图级 2、微差级 1。等权会把微差轴的分量放大到和骨架一样重。
const WEIGHT = {
  // 骨架级：决定「这是什么版面」的
  目录方位: 3, 首屏栏数: 3, hero形态: 3, 页面基底: 3, 首屏密度: 3,
  // 构图级：决定「第一眼感觉」的
  标题对齐: 2, 标题量级: 2, 版心: 2, 次级网格: 2,
  // 微差级：容易撞、且撞了也不像的
  明暗: 1, 首屏图形: 1, 深色块: 1,
};

const rejected = process.argv.includes('--ledger') || process.argv.includes('--json');
if (process.argv.includes('--ledger') && !process.argv.includes('--json')) {
  console.log('已废弃的方案台账（REJECTED）：');
  for (const r of REJECTED) {
    console.log(`  ✗ ${r.id}：${r.what}`);
    console.log(`    不可用：${r.why}`);
    if (r.evidence) console.log(`    实测：${r.evidence}`);
    if (r.replacedBy) console.log(`    替代：${r.replacedBy}`);
  }
  process.exit(0);
}

if (!fs.existsSync(CORPUS) || !fs.statSync(CORPUS).isDirectory()) {
  console.error(`SKIP —— 语料目录不存在：${CORPUS}`);
  process.exit(2);
}

const dirs = fs.readdirSync(CORPUS, { withFileTypes: true })
  .filter((d) => d.isDirectory() && !d.name.startsWith(('.', '_'))
    && fs.existsSync(path.join(CORPUS, d.name, 'index.html')))
  .map((d) => d.name).sort();

if (dirs.length < 2) {
  console.error(`SKIP —— ${CORPUS} 下只有 ${dirs.length} 本，没有可比对象`);
  process.exit(2);
}

const pw = await loadPlaywright(CORPUS);
if (!pw) {
  console.error('SKIP —— playwright 未安装（记 SKIP，不记 PASS）');
  process.exit(2);
}
const chromium = pw.chromium ?? pw.default?.chromium;

let browser;
try {
  browser = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
  });
} catch (e) {
  console.error('SKIP —— 浏览器起不来：' + e.message.split('\n')[0]);
  process.exit(2);
}

const measured = {};
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });

for (const d of dirs) {
  const p = await ctx.newPage();
  const targetUrl = pathToFileURL(path.join(CORPUS, d, 'index.html')).href;
  try {
    await p.goto(targetUrl, { waitUntil: 'load', timeout: 20000 });
  } catch {
    await p.close();
    continue;
  }
  if (hasFonts) { await p.addStyleTag({ path: FONT_CSS }); await p.evaluate(() => document.fonts.ready); }
  await p.waitForTimeout(300);
  measured[d] = bucket(await p.evaluate(measure));
  await p.close();
}
await browser.close();

// ── 判别力：某轴只有 ≤2 种取值就是退化，它提供不了区分信息
const dist = {};
for (const a of AXES) dist[a] = [...new Set(dirs.map((d) => measured[d][a]))];
// 退化轴的处置（这条踩过两次坑，写清逻辑）：
//
// 「某轴在某取值上高度集中」有两种完全不同的含义：
//   (a) 这条轴在本语料里没有区分力 —— 该剔除，否则会把「都浅色」当成「很像」的证据；
//   (b) 整个语料已经同质化 —— 该报警，绝不能剔除。
//
// 实测踩到的错误：拿 2 本 / 3 本逐字节相同的副本做负向测试时，(b) 被当成 (a)，
// 每条轴都因「只有 1 种取值」被剔除 → 「没有可用轴」→ SKIP →
// **完全同质化反而被放行**。
//
// 所以先把 (b) 判掉：若**所有**轴都退化，说明语料整体没有分化，直接按最严重处理。
const concentration = {};
for (const a of AXES) {
  const cnt = {};
  for (const d of dirs) cnt[measured[d][a]] = (cnt[measured[d][a]] || 0) + 1;
  concentration[a] = Math.max(...Object.values(cnt)) / dirs.length;
}
const allFlat = AXES.every((a) => concentration[a] >= 0.875);
// 退化阈值按权重分档：骨架级（权重 3）要 ≥7/8 集中才算退化，
// 微差级（权重 1）只要 ≥6/8 就剔除——它们本来就容易撞，留着会把「都深一点」当成很像。
const degenLine = (a) => (WEIGHT[a] >= 3 ? 0.875 : WEIGHT[a] === 2 ? 0.875 : 0.75);
const degenerate = allFlat ? [] : AXES.filter((a) => concentration[a] >= degenLine(a));
const usable = AXES.filter((a) => !degenerate.includes(a));

console.log(`版面重合度检查  ${CORPUS}  ${dirs.length} 本  ${hasFonts ? '（已注入 CJK 字体）' : '（无字体：字宽轴的读数不可信）'}`);
console.log('-'.repeat(72));
for (const a of AXES) {
  const cnt = {};
  for (const d of dirs) cnt[measured[d][a]] = (cnt[measured[d][a]] || 0) + 1;
  const tag = degenerate.includes(a) ? '  ← 退化（某值占 ≥7/8，不计入重合度）' : '';
  console.log(`  ${a.padEnd(6)} ${String(dist[a].length)}种 ${JSON.stringify(cnt)}${tag}`);
}
console.log('-'.repeat(72));

// 防静默：某本所有轴都落在同一个兜底值，说明页面根本没打开成功，
// 此时算出的重合度是假的（曾经产出过 NaN% / 无过度重合的错误结论）。
for (const d of dirs) {
  const vals = Object.values(measured[d]);
  if (vals.every((v) => v === 'none' || v === '无' || v === null)) {
    console.error(`SKIP —— ${d} 的 9 条轴全部取到兜底值，页面可能没打开成功；不产出重合度结论`);
    process.exit(2);
  }
}

const pairs = [];
for (let i = 0; i < dirs.length; i++) {
  for (let j = i + 1; j < dirs.length; j++) {
    const same = usable.filter((a) => measured[dirs[i]][a] === measured[dirs[j]][a]);
    if (!usable.length) { console.error('SKIP —— 没有可用轴（全部退化）'); process.exit(2); }
    // ── 两段式打分（2026-12 改，原来的加权加总与体感不一致）
    //
    // 旧法是加权加总：相同轴权重和 / 可用轴权重和。它有两个方向相反的毛病：
    //   (a) 强信号被摊薄：cells ↔ moyashimon 都有「左侧索引 + 三栏 + bento 卡」，
    //       这个组合一眼就像，却因为配色/标题量级不同被压到 52%；
    //   (b) 弱轴堆分虚高：maoyuu ↔ moyashimon 靠七条里五条权重 1–2 的弱轴撑到 62%，
    //       一条骨架级证据都没有。
    // 所以不再把轴相加，改成两段：
    //   第一段——骨架命中。权重 3 的轴撞了几条？这是「像不像」的主判据。
    //   第二段——底色基调。明暗（亮度剖面）+ 页面基底 这两条决定「第一眼什么颜色」，
    //           它们不参与骨架计数，单独作为一个否决/加剧项。
    // 这样强信号不会被弱轴稀释，弱轴也堆不出一个高分数。
    // 骨架分两类计：构成证据 vs 缺席证据。
    // 「都有目录在左」「都没有侧栏」是缺席证据——两本都缺某样东西，
    // 不构成「长得像」的理由，却和「都有深色整幅 hero」拿到同样的分。
    // 实测假阳性：nausicaa ↔ shokugeki 骨架 3/4（目录方位、首屏栏数、页面基底）
    // 全是「都没侧栏 / 都两栏 / 都浅底」，配色基调 2/2，总分 81%；
    // 但并排看完全不像——nausicaa 浅底左侧标题 + 右侧深色堆叠面板，
    // shokugeki 深色整幅 hero 居中标题 + 一行圆形胶囊。
    // 真正的差别在 hero形态（一深一浅），它一条就把两者分开了。
    const FORMING = ['hero形态', '首屏栏数', '目录方位'];
    const spine = same.filter((a) => WEIGHT[a] >= 3);
    const spineTot = usable.filter((a) => WEIGHT[a] >= 3);
    const forming = spine.filter((a) => FORMING.includes(a));
    const formingTot = spineTot.filter((a) => FORMING.includes(a));
    // hero形态 是「这一屏长什么样」的定义性证据，判等时它的份量应高于其余骨架轴。
    const heroSame = usable.includes('hero形态')
      && measured[dirs[i]]['hero形态'] === measured[dirs[j]]['hero形态'];

    const tone = ['明暗', '页面基底'].filter((a) => usable.includes(a));
    const toneSame = tone.filter((a) => measured[dirs[i]][a] === measured[dirs[j]][a]).length;

    const formingRate = formingTot.length ? forming.length / formingTot.length : 0;
    const toneRate = tone.length ? toneSame / tone.length : 0;
    // 综合：构成型骨架（0.6）+ 底色（0.25）+ hero形态 单独一项（0.15）。
    // hero 单列是为了让「首屏长什么样」有一票的实际分量，而不是被并进平均数里。
    const ratio = 0.6 * formingRate + 0.25 * toneRate + 0.15 * (heroSame ? 1 : 0);
    pairs.push({ a: dirs[i], b: dirs[j], same, ratio,
      formingRate, toneRate, heroSame,
      spineHit: spine, spineTot, formingHit: forming, formingTot,
      toneHit: toneSame, toneTot: tone.length,
      sameW: same.map((a) => `${a}(${WEIGHT[a]})`) });
  }
}
pairs.sort((x, y) => y.ratio - x.ratio);

const over = pairs.filter((p) => p.ratio >= THRESH);
if (allFlat) {
  console.log('⚠ 所有轴都高度集中（每轴都有 ≥87.5% 的手册取同一值）——');
  console.log('  这不是「轴没用」，而是**这批手册整体没有分化**。按最严重处理，不剔除任何轴。');
}
console.log(`可判轴 ${usable.length}/${AXES.length}（剔除退化轴：${degenerate.join('、') || '无'}）`);
const usW = usable.reduce((s, a) => s + WEIGHT[a], 0);
const spineTotN = usable.filter((a) => WEIGHT[a] >= 3).length;
console.log(`阈值：${(THRESH * 100).toFixed(0)}%（构成型骨架 × 0.6 + 底色 × 0.25 + hero形态 × 0.15；可判轴 ${usable.length} 条）`);

// 每次运行都打印台账，避免「试过又忘了」重复踩坑
if (rejected) {
  console.log('');
  console.log('已废弃的方案（记录在此，不要重试）：');
  for (const r of REJECTED) {
    console.log(`  ✗ ${r.id}：${r.what}`);
    console.log(`    不可用：${r.why}`);
    if (r.evidence) console.log(`    实测：${r.evidence}`);
    if (r.replacedBy) console.log(`    替代：${r.replacedBy}`);
  }
}
console.log('');
console.log('重合度最高的 6 对：');
for (const p of pairs.slice(0, 6)) {
  const mark = p.ratio >= THRESH ? '✗' : '·';
  console.log(`  ${mark} ${(p.ratio * 100).toFixed(0).padStart(3)}%  ${p.a} ↔ ${p.b}  （构成 ${p.formingHit.length}/${p.formingTot.length}${p.formingHit.length ? '：' + p.formingHit.join('、') : ''} ｜ hero ${p.heroSame ? '同' : '异'} ｜ 底色 ${p.toneHit}/${p.toneTot}）`);
}

console.log('-'.repeat(72));
if (over.length) {
  console.log(`提示：${over.length} 对整体重合度过高（同构且同脸，需要改其中一本的版式）`);
  console.log('      改法在 references/visual-theme-factory.md 第 2 节：换隐喻来源，不是改数字。');
  console.log('      「只把数字改到不重」会被 check_identity_source.py 的 THEME-SOURCE 理由比对挡住。');
} else {
  console.log(`无过度重合：最像的一对是 ${pairs[0].a} ↔ ${pairs[0].b}（${(pairs[0].ratio * 100).toFixed(0)}%），仍在阈值内`);
  console.log('      注意：这只说明版面轴没有重合，不说明「好看」或「有作品气质」——那仍要并排看截图。');
}

if (JSON_OUT) {
  fs.writeFileSync(JSON_OUT, JSON.stringify({
    corpus: CORPUS, axes: AXES, weights: WEIGHT, degenerate, usable, rejected: REJECTED,
    threshold: THRESH, measured, pairs,
  }, null, 2));
  console.log(`JSON → ${JSON_OUT}`);
}
process.exit(over.length ? 1 : 0);
