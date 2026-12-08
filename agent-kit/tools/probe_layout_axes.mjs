#!/usr/bin/env node
/**
 * 探针：量一批**候选版面轴**，看哪些在现有 8 本里真的会变。
 *
 * ## 为什么要有这个文件
 *
 * 12d 原来的 6 位里有 4 位退化成了常量（接地 7/8 浅、动效 7/8 过渡、圆角与字号各 2 种取值），
 * 于是它把 4 个常量当 4 个变量在计数——「撞 4 位」这个阈值因此要么永不触发、要么误报。
 *
 * 换判据时犯过一个错：拿首页截图的 8×8 RGB 网格欧氏距离当主判据。实测它把
 * maoyuu ↔ moyashimon（一本羊皮纸加红框、一本绿顶栏居中构图）判成「最像」——
 * 因为 7 本都是浅底，网格被底色主导，量的是「底色像不像」而不是「构图像不像」。
 *
 * 所以改成从 DOM 量版面轴。这里只输出**连续量与原始取值**，分箱与阈值留给 python 侧，
 * 这样调箱子不用重新渲染。
 *
 * 用法：
 *   CHROMIUM_PATH=/tmp/chromium/chromium LD_LIBRARY_PATH=/tmp/chromium/al2023/lib \
 *   node agent-kit/tools/probe_layout_axes.mjs /tmp/axes.json doc/*​/
 */

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const OUT = process.argv[2] || '/tmp/axes.json';
const hbs = process.argv.slice(3);
const SANS = '/tmp/fz/package/files';
const SERIF = '/tmp/fz2/package/files';
const CSS = '/tmp/fontcss/combo.css';

const browser = await chromium.launch({
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
});

const measure = () => {
  const VW = innerWidth, VH = innerHeight;
  const rectOf = (el) => {
    const r = el.getBoundingClientRect();
    return { x: r.x, y: r.y, w: r.width, h: r.height };
  };
  const visible = (el) => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 8 && r.height > 8;
  };

  // ── 1. 主导航方位：面积最大且贴边的 nav / 侧栏
  const navish = [...document.querySelectorAll('nav, aside, [class*="rail"], [class*="sidebar"]')].filter(visible);
  let navPos = 'none', navW = 0, navArea = 0;
  for (const el of navish) {
    const r = rectOf(el);
    if (r.h < 80) continue;
    const isLeft = r.x < VW * 0.12 && r.h > r.w && r.w < VW * 0.45;
    const isRight = r.x + r.w > VW * 0.88 && r.h > r.w && r.w < VW * 0.45;
    const isTop = r.y < VH * 0.28 && r.h < VH * 0.3 && r.w > VW * 0.6;
    const area = r.w * r.h;
    if ((isLeft || isRight || isTop) && area > navArea) {
      navArea = area;
      navPos = isLeft ? 'left' : isRight ? 'right' : 'top';
      navW = Math.round(r.w);
    }
  }

  // ── 2. 正文容器宽度占比（满幅 / 定宽居中）
  let contentW = 0;
  for (const el of [...document.querySelectorAll('main, [class*="container"], [class*="shell"], [class*="wrap"]')].filter(visible)) {
    const r = rectOf(el);
    if (r.h > VH * 0.5 && r.w > contentW) contentW = r.w;
  }

  // ── 3. 首屏并排主区块数（按 x 聚类）
  const blocks = [...document.querySelectorAll('section, article, aside, main, nav, div')]
    .filter(visible)
    .map(rectOf)
    .filter((r) => r.y < VH * 0.9 && r.w > VW * 0.15 && r.h > 200 && r.y < VH * 0.85);
  const xs = [];
  for (const r of blocks.slice().sort((a, b) => a.w - b.w)) {
    if (!xs.some((x) => Math.abs(x - r.x) < VW * 0.08)) xs.push(r.x);
  }
  const columns = Math.min(xs.length, 4);

  // ── 4. hero 是否撑满视口宽
  const hero = blocks.slice().sort((a, b) => b.w * b.h - a.w * a.h)[0] || { x: 0, y: 0, w: 0, h: 0 };
  const heroFullBleed = hero.w > VW * 0.92;

  // ── 5. 首屏色块结构
  //      教训：hero 的底色绝大部分写在 background-image（渐变）里，backgroundColor 是透明的。
  //      之前只量 backgroundColor，8 本被全判成「裸排版」——一个把差别抹平的 bug。
  //      所以改成量「首屏里有多少面积被非页面底色的块覆盖」，以及「最大单块色域占首屏比」。
  const pageBg = getComputedStyle(document.body).backgroundColor;
  const covered = [];   // 每块：面积比 + 亮度
  for (const el of document.querySelectorAll('section, article, aside, main, header, div')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width < VW * 0.25 || r.height < 120) continue;
    if (r.top > VH || r.bottom < 0) continue;          // 只看首屏
    const paints = (cs.backgroundColor && cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor !== pageBg)
                || (cs.backgroundImage && cs.backgroundImage !== 'none');
    if (!paints) continue;
    const visH = Math.max(0, Math.min(r.bottom, VH) - Math.max(r.top, 0));
    covered.push({ area: (Math.min(r.width, VW) * visH) / (VW * VH), bg: cs.backgroundColor, img: cs.backgroundImage });
  }
  const coveredRatio = +Math.min(1, covered.reduce((s, c) => s + c.area, 0) / 3).toFixed(3); // 除以 3 粗略去嵌套重叠
  const bigBlock = covered.slice().sort((a, b) => b.area - a.area)[0] || null;
  // hero 形态按「最大色块的覆盖方式」分：满宽色带 / 局部卡片 / 只有渐变背景 / 裸排版
  let heroShape = '裸排版';
  if (bigBlock) {
    const isFull = bigBlock.area > 0.45;
    const isGradient = bigBlock.img && bigBlock.img !== 'none';
    heroShape = isFull ? (isGradient ? '满幅渐变' : '满幅色带') : (isGradient ? '局部渐变' : '局部卡片');
  }

  // ── 6. 首屏明暗主导：5×5 DOM 采样，含祖先链 alpha 合成，取亮度中位数
  const lums = [];
  for (let iy = 1; iy <= 5; iy++) {
    for (let ix = 1; ix <= 5; ix++) {
      let node = document.elementFromPoint((VW * ix) / 6, (VH * iy) / 6);
      let found = null, hops = 0;
      while (node && hops++ < 8) {
        const m = getComputedStyle(node).backgroundColor
          .match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
        if (m && (m[4] === undefined || parseFloat(m[4]) >= 0.5)) { found = m; break; }
        node = node.parentElement;
      }
      if (found) lums.push((0.2126 * found[1] + 0.7152 * found[2] + 0.0722 * found[3]) / 255);
    }
  }
  lums.sort((a, b) => a - b);
  const firstScreenLum = lums.length ? +lums[Math.floor(lums.length / 2)].toFixed(3) : null;

  return {
    navPos, navW,
    contentRatio: +(contentW / VW).toFixed(3),
    columns,
    heroFullBleed,
    heroShape,
    coveredRatio,
    firstScreenLum,
  };
};

const result = {};
for (const hb of hbs) {
  const name = path.basename(hb);
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.route('**/__f/sans/**', (r) =>
    r.fulfill({ path: path.join(SANS, r.request().url().split('/__f/sans/')[1]), contentType: 'font/woff2' }));
  await ctx.route('**/__f/serif/**', (r) =>
    r.fulfill({ path: path.join(SERIF, r.request().url().split('/__f/serif/')[1]), contentType: 'font/woff2' }));
  await ctx.route('**/__font.css', (r) => r.fulfill({ path: CSS, contentType: 'text/css' }));
  const p = await ctx.newPage();
  await p.goto(`http://127.0.0.1:8080/${hb}/`, { waitUntil: 'load', timeout: 30000 });
  await p.addStyleTag({ url: '/__font.css' });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(900);
  result[name] = await p.evaluate(measure);
  await p.close();
  await ctx.close();
  console.log(`  ${name.padEnd(20)} ${JSON.stringify(result[name])}`);
}

await browser.close();
fs.writeFileSync(OUT, JSON.stringify(result, null, 2));
console.log(`\n→ ${OUT}`);
