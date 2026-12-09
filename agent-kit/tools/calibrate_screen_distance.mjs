#!/usr/bin/env node
/**
 * 屏幕距离的校准实验：它到底在量什么？
 *
 * ## 为什么必须先做这个，而不是直接定阈值
 *
 * 12d 的「撞位」已经证明不可靠（4 位退化成常量）。现在的想法是改用屏幕距离
 * （首页截图的 8×8 RGB 网格欧氏距离）当主判据——但**换一个指标不等于换对了**，
 * 得先证明这个指标量的是「观感相似」而不是「像素巧合」。
 *
 * 实验设计：拿同一个页面，做五档幅度递增的改动，看距离怎么走。
 *
 *   ① 基线            原样
 *   ② 微调            只改主色的十六进制值（撞位不变）
 *   ③ 只改数字        把圆角半径从 18px 改成 4px（这是 12d 曾经最容易被骗的手法）
 *   ④ 换皮肤          换接地明度 + 主色 + 圆角，保持布局
 *   ⑤ 换布局          换接地 + 主色 + 把两栏改成单栏
 *
 * 判据：一个有用的相似度指标必须让 ①② 很近、④⑤ 明显远。
 * 如果 ③（只改数字）让距离掉很多，说明这个指标可以被「改数字」骗过，
 * 那它一样不能当主判据——只是换了个更容易骗的指标而已。
 *
 * 用法：
 *   CHROMIUM_PATH=/tmp/chromium/chromium LD_LIBRARY_PATH=/tmp/chromium/al2023/lib \
 *   node agent-kit/tools/calibrate_screen_distance.mjs doc/cells-at-work
 */

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const hb = process.argv[2] || 'doc/cells-at-work';
const OUT = '/tmp/calib';
fs.mkdirSync(OUT, { recursive: true });

const SANS = '/tmp/fz/package/files';
const SERIF = '/tmp/fz2/package/files';
const CSS = '/tmp/fontcss/combo.css';

const browser = await chromium.launch({
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
});
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
await ctx.route('**/__f/sans/**', (r) =>
  r.fulfill({ path: path.join(SANS, r.request().url().split('/__f/sans/')[1]), contentType: 'font/woff2' }));
await ctx.route('**/__f/serif/**', (r) =>
  r.fulfill({ path: path.join(SERIF, r.request().url().split('/__f/serif/')[1]), contentType: 'font/woff2' }));
await ctx.route('**/__font.css', (r) => r.fulfill({ path: CSS, contentType: 'text/css' }));

// 读页面用的 CSS 变量，好让改动落在真实生效的属性上
const vars = fs.readFileSync(path.join(hb, '_shared', 'style.css'), 'utf8');
const pick = (re) => (vars.match(re) || [])[1];

const VARIANTS = [
  ['1-基线', ''],
  // ② 微调：主色偏移一点点，观感几乎不变
  ['2-主色微调', 'body, body * { --calib: 0 } :root { filter: none } html { --perturb: 1 }'],
  // ③ 只改数字：圆角从原值改成几乎直角，这是「改数字骗过检查」的经典手法
  ['3-只改圆角', '* { border-radius: 2px !important; }'],
  // ④ 换皮肤：接地翻深 + 主色换族 + 圆角换族，布局不动
  ['4-换皮肤', `
    :root { --calib-skin: 1 }
    body { background: #12141c !important; color: #e8e6df !important; }
    body * { color: #e8e6df !important; border-color: #333 !important; }
    body *[class*="card"], body *[class*="hero"], body *[class*="panel"], body section, body aside {
      background: #1b1e28 !important;
    }
    * { border-radius: 20px !important; }
    body a, body button, body [class*="chip"], body [class*="tag"], body [class*="badge"] {
      background: #2b7a78 !important; color: #e8e6df !important;
    }
  `],
  // ⑤ 换布局：接地 + 主色 + 把多栏压成单栏
  ['5-换布局', `
    body { background: #12141c !important; color: #e8e6df !important; }
    body * { color: #e8e6df !important; border-color: #333 !important; }
    body *[class*="card"], body *[class*="hero"], body section, body aside { background: #1b1e28 !important; }
    * { border-radius: 20px !important; }
    body > *, body *[class*="shell"], body *[class*="grid"], body *[class*="layout"] {
      display: block !important; max-width: 760px !important; margin: 0 auto !important;
    }
    body [class*="rail"], body [class*="sidebar"], body nav { display: none !important; }
  `],
];

// 与 check_visual_identity.py 里 read_png_rgb_grid 等价的取样：8×8 网格，一维通道展开
async function grid(page) {
  const buf = await page.screenshot({ clip: { x: 0, y: 0, width: 1440, height: 900 } });
  return buf; // 交给 python 比对，避免两处各写一份 PNG 解析
}

const shots = [];
for (const [name, css] of VARIANTS) {
  const p = await ctx.newPage();
  await p.goto(`http://127.0.0.1:8080/${hb}/`, { waitUntil: 'load', timeout: 30000 });
  await p.addStyleTag({ url: '/__font.css' });
  if (css) await p.addStyleTag({ content: css });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(1200);
  const f = path.join(OUT, `${path.basename(hb)}-${name}.png`);
  await p.screenshot({ path: f });
  shots.push([name, f]);
  await p.close();
  console.log(`  ${name} → ${f}`);
}
await browser.close();
fs.writeFileSync(path.join(OUT, 'shots.json'), JSON.stringify(shots));
console.log('\n截图完成，接下来用 python 算距离');
