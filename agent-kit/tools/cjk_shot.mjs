#!/usr/bin/env node
/**
 * 沙箱侧的可视化工具：给 8 本手册补中文字体 + 出对比截图。
 *
 * ## 为什么要这个脚本
 *
 * 沙箱里没有中文字体，截图里所有中文都渲染成方块（□）。过去因此得出过一条错误结论：
 * 「无 CJK 字体时字面全退化成无法判定」——那条结论本身没错，但它掩盖了另一半事实：
 * **只要把字体喂进去，渲染测量就能正常做**。这个脚本就是喂字体那一层。
 *
 * ## 它做什么
 *
 *   1. 用 playwright 的 `route()` 把 `@fontsource/noto-sans-sc` 与 `noto-serif-sc` 的
 *      woff2 切片从本地磁盘供给页面（不联网、不走 CDN），因为 8 本的 font-family
 *      同时用到 sans 与 serif 两族。
 *   2. 截首页图；`--pair a,b` 时把两本拼成一张并排图，便于肉眼判「像不像」。
 *
 * ## 依赖（沙箱重置后需重建，见 references/validation-playbook.md §3.3）
 *
 *   npm i -D playwright
 *   npm pack @sparticuz/chromium && tar xzf ...    # 沙箱没有 GPU，用它的二进制
 *   npm pack @fontsource/noto-sans-sc @fontsource/noto-serif-sc && tar xzf ...
 *
 *   CHROMIUM_PATH=/tmp/chromium/chromium \
 *   LD_LIBRARY_PATH=/tmp/chromium/al2023/lib \
 *   node agent-kit/tools/cjk_shot.mjs --out /tmp/shots --pages doc/orb doc/maoyuu
 *
 * ## 已知限制
 *
 *   · 字体是**注入**的，不是页面自己声明的。所以这里出来的截图适合判「构图/密度/留白」，
 *     不适合判「这本手册选的字体对不对」——后者在沙箱里永远测不了。
 *   · 需要 `--disable-gpu --disable-software-rasterizer`：容器里 ANGLE/Vulkan 初始化失败
 *     会让整个浏览器起不来（实测报 `eglInitialize SwANGLE failed`）。
 */

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const argv = process.argv.slice(2);
const getArg = (k, d = null) => {
  const i = argv.indexOf(k);
  return i >= 0 ? argv[i + 1] : d;
};
const has = (k) => argv.includes(k);

const OUT = getArg('--out', '/tmp/shots');
const PORT = getArg('--port', '8080');
const PAIR = getArg('--pair', null);
const PAGES = argv.filter((a, i) => !a.startsWith('--') && !(i > 0 && argv[i - 1].startsWith('--')));

const SANS = '/tmp/fz/package/files';
const SERIF = '/tmp/fz2/package/files';
const CSS = '/tmp/fontcss/combo.css';

fs.mkdirSync(OUT, { recursive: true });

if (!fs.existsSync(CSS)) {
  console.error(`缺少字体注入表 ${CSS}。先按文件头注释解包 @fontsource 包，或用 --no-font 出无字体截图。`);
  if (!has('--no-font')) process.exit(2);
}

const browser = await chromium.launch({
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  // 这四条在无 GPU 容器里是必需的，不是可选优化
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
});

const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });

if (!has('--no-font')) {
  await ctx.route('**/__f/sans/**', (r) =>
    r.fulfill({
      path: path.join(SANS, decodeURIComponent(r.request().url().split('/__f/sans/')[1])),
      contentType: 'font/woff2',
    }));
  await ctx.route('**/__f/serif/**', (r) =>
    r.fulfill({
      path: path.join(SERIF, decodeURIComponent(r.request().url().split('/__f/serif/')[1])),
      contentType: 'font/woff2',
    }));
  await ctx.route('**/__font.css', (r) => r.fulfill({ path: CSS, contentType: 'text/css' }));
}

async function shot(name, url) {
  const p = await ctx.newPage();
  await p.goto(`http://127.0.0.1:${PORT}${url}`, { waitUntil: 'load', timeout: 30000 });
  if (!has('--no-font')) {
    await p.addStyleTag({ url: '/__font.css' });
    await p.evaluate(() => document.fonts.ready);
  }
  await p.waitForTimeout(1200); // 让入场动画收敛到静帧
  const file = path.join(OUT, `${name}.png`);
  await p.screenshot({ path: file });
  // 顺带报一个能验字体真的生效的数：中文字宽是否等于满宽
  const probe = await p.evaluate(() => {
    const c = document.createElement('canvas').getContext('2d');
    c.font = '40px "Noto Serif SC"';
    const a = c.measureText('知').width;
    c.font = '40px monospace';
    const b = c.measureText('知').width;
    return { serif: +a.toFixed(1), mono: +b.toFixed(1) };
  });
  await p.close();
  console.log(`  ${name.padEnd(20)} ${file}  （知：serif ${probe.serif}px / mono ${probe.mono}px）`);
  return file;
}

const made = [];
for (const spec of PAGES) {
  const name = path.basename(spec);
  const url = spec.startsWith('http') ? spec : `/${spec}/`;
  made.push([name, await shot(name, url.endsWith('/') ? url : url + '/')]);
}
if (PAIR) {
  // 并排图：两本同宽拼一张，比来回切图更容易看出「像不像」
  const [a, b] = PAIR.split(',');
  const pa = made.find(([n]) => n === a);
  const pb = made.find(([n]) => n === b);
  if (pa && pb) {
    const html = `<body style="margin:0;background:#111;display:flex">
      ${[pa, pb].map(([n, f]) => `<div style="flex:1"><div style="color:#eee;font:12px/1.6 sans-serif;padding:4px 8px">${n}</div>
      <img src="file://${f}" style="width:100%;display:block"></div>`).join('')}
      </body>`;
    const tmp = path.join(OUT, '_pair.html');
    fs.writeFileSync(tmp, html);
    const p = await ctx.newPage({ viewport: { width: 2880, height: 900 } });
    await p.goto('file://' + tmp);
    await p.waitForTimeout(400);
    await p.screenshot({ path: path.join(OUT, `pair-${a}-vs-${b}.png`) });
    await p.close();
    console.log(`  并排图 → ${path.join(OUT, `pair-${a}-vs-${b}.png`)}`);
  }
}

await browser.close();
console.log(`\n共 ${made.length} 张 → ${OUT}`);
