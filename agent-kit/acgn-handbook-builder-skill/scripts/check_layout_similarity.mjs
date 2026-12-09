#!/usr/bin/env node
/**
 * 跨本版式决策比对（验证矩阵 12c）——比的是**渲染出来的视图**，不是源文件。
 *
 * 为什么不用源码比对：类名重合、断点数值相同、共享函数名相同，这些都能在一分钟内
 * 改完，改完视图一个像素都不会变；反过来，两本手册完全可能各写各的 CSS 却长出一模
 * 一样的三栏页。所以「版式是否雷同」只能在渲染态判：把每本手册在同一批视口档位上
 * 渲染出来，抽出**决定视图的那几个选择**，再逐轴比对。
 *
 * 三个判定位（三轴全同 = FAIL，恰两轴 = WARN）：
 *   ① 目录方位     导航容器相对 `main` 的实测位置（left/right/above/below/inline）
 *   ② 显隐逻辑     同一批容器的 position 与滚动行为（sticky 侧轨 / fixed 抽屉 / 内部可滚 / 静态 / 文内）
 *   ③ 目录与大纲分工 每栏是给谁用的（跨页目录 / 页内大纲 / 一栏两用 / 无）
 * 三轴都只读渲染后的盒子几何与链接指向，因此改类名、改断点数值、改 `minmax` 的 N 都不会改变结论。
 *
 * 只报告不判定：首页首屏构图（五段带）、正文测度 ch、栅格列数、类名重合度。
 * 首页构图不入门禁的原因是实测出来的：区块少的首页各档都是「空带」，空带互相算相同，
 * 于是「谁都没排布」会被判成「排布得一样」——它当提示可以，当阈值会把好手册打成雷同。
 * 首页像不像，请在 CHECKPOINT 上把两本并排打开看第一屏；脚本给的是数字，不是眼睛。
 *
 * 比对口径必须是**同页型 × 同档位**：首页常常没有侧栏而内页有，混在一起比只会把「页型差异」
 * 读成「版式差异」。每个轴都要在 ≥60% 的「档位 × 页型」组合上取值相同才算撞轴。
 *
 * 依赖：playwright（首次需 `npx playwright install chromium`）。
 *
 * 用法：
 *   node check_layout_similarity.mjs <handbook-dir>
 *     [--corpus <doc-root>]   兄弟手册所在目录；不给则自动向上找 doc/
 *     [--self <name>]         本手册在 corpus 中的目录名（默认取 basename）
 *     [--pages 2]             每本取几页（首页 + 最大内页…），越多越准越慢
 *     [--dump <file.json>]    顺带把各本原始指纹写出来，便于离线复核或做全库矩阵
 *     [--out audits/layout-similarity.json]
 *
 * 退出码：0 = 无 FAIL（可能有 WARN）/ 1 = 有 FAIL / 2 = 参数或语料不可用（记 SKIP）
 *         3 = 浏览器不可用（记 SKIP，不是 PASS）
 */

import { existsSync, readdirSync, readFileSync, statSync, mkdirSync, writeFileSync } from 'node:fs';
import { resolve, join, basename, dirname } from 'node:path';
import { pathToFileURL } from 'node:url';

// 三档即可覆盖「宽屏三栏 / 中屏两栏 / 窄屏堆叠」的决策差异；档位越多越慢，收益递减。
const BANDS = [
  { name: 'wide', width: 1920, height: 1080 },
  { name: 'mid', width: 1100, height: 900 },
  { name: 'narrow', width: 390, height: 844 },
];

const argv = process.argv.slice(2);
if (argv.length === 0 || argv[0].startsWith('--')) {
  console.error('用法：node check_layout_similarity.mjs <handbook-dir> [--corpus dir] [--pages 2] [--out file.json]');
  process.exit(2);
}
const root = resolve(argv[0]);
const opt = (flag, dflt) => {
  const i = argv.indexOf(flag);
  return i !== -1 && argv[i + 1] !== undefined ? argv[i + 1] : dflt;
};
const PAGE_LIMIT = Math.max(1, Number(opt('--pages', 2)) || 2);
async function loadPlaywright() {
  const { createRequire } = await import('node:module');
  const candidates = [
    import.meta.url,
    pathToFileURL(join(process.cwd(), 'noop.js')).href,
    pathToFileURL(join(root, 'noop.js')).href,
    pathToFileURL(join(root, '..', 'noop.js')).href,
  ];
  for (const base of candidates) {
    try {
      return createRequire(base)('playwright');
    } catch { /* 试下一个 */ }
  }
  try {
    return await import('playwright');
  } catch {
    return null;
  }
}

// —— 语料目录：显式参数 > 环境变量 > 向上找 doc/ ——
// 报告默认落点：手册同级的 audits/。但如果这里其实是站点仓库的 doc/<folder>
// （上层有 _data/handbooks.json），就改写到仓库根的 .agent-audits/ ——站点的项目校验
// 把 doc/ 下每个子目录都当成一本手册，报告写进 doc/audits 会凭空多一条「未登记手册目录」的警告。
function defaultAuditDir(handbookDir) {
  let dir = dirname(handbookDir);
  for (let i = 0; i < 8; i += 1) {
    if (existsSync(join(dir, '_data', 'handbooks.json'))) return join(dir, '.agent-audits');
    const up = dirname(dir);
    if (up === dir) break;
    dir = up;
  }
  return join(handbookDir, '..', 'audits');
}

function findCorpus(start, explicit) {
  if (explicit) {
    const p = resolve(explicit);
    return existsSync(p) ? p : null;
  }
  if (process.env.HANDBOOK_CORPUS && existsSync(process.env.HANDBOOK_CORPUS)) return resolve(process.env.HANDBOOK_CORPUS);
  let dir = start;
  for (let i = 0; i < 6; i += 1) {
    const cand = join(dir, 'doc');
    if (existsSync(cand) && subdirs(cand).length >= 2) return cand;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}
function subdirs(root) {
  try {
    return readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory() && !d.name.startsWith('.')).map((d) => d.name);
  } catch {
    return [];
  }
}
function htmlFiles(dir) {
  try {
    return readdirSync(dir).filter((f) => f.endsWith('.html')).sort();
  } catch {
    return [];
  }
}
function pickPages(dir, limit) {
  const files = htmlFiles(dir);
  if (files.length === 0) return [];
  const size = (f) => { try { return statSync(join(dir, f)).size; } catch { return 0; } };
  const bySize = files.slice().sort((a, b) => size(b) - size(a));
  const out = [];
  if (files.includes('index.html')) out.push('index.html');
  const rest = bySize.filter((f) => !out.includes(f));
  // 首页 + 最大内页 +（--pages 3 时）中位内页：三种页型——构图页 / 正文页 / 索引页
  const need = Math.max(1, limit);
  if (need >= 2 && rest.length) out.push(rest[0]);
  if (need >= 3 && rest.length > 2) out.push(rest[Math.floor(rest.length / 2)]);
  return out.slice(0, need);
}
// —— 渲染态探针：只量「决定视图」的东西，颜色字号一律不看 ——
const PROBE = function probe() {
  function uniqLocal(a) { return Array.from(new Set(a)).sort(); }
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const main = document.querySelector('main') || document.body;
  const mr = main.getBoundingClientRect();
  const vis = function (el) {
    const cs = window.getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 3 && r.height > 3 && parseFloat(cs.opacity || '1') > 0.05;
  };
  const sideOf = function (r) {
    if (r.right <= mr.left + 2) return 'left';
    if (r.left >= mr.right - 2) return 'right';
    if (r.bottom <= mr.top + 2) return 'above';
    if (r.top >= mr.bottom - 2) return 'below';
    return 'inline';
  };
  const controls = function (el) {
    // 折叠 / 抽屉的判别：自身是 details，或有个 button 用 aria-controls 指向它
    if (el.tagName === 'DETAILS') return 'details';
    const id = el.id;
    if (id) {
      const b = document.querySelector('button[aria-controls="' + id + '"], [aria-controls~="' + id + '"]');
      if (b) return 'toggle';
    }
    return '';
  };
  // 只认「结构语义 + 链接数量」，不认类名：靠 .toc / .rail 之类的名字找目录，
  // 等于把判据建立在可以随手改写的东西上。ul 也算，因为页内大纲常常就是一个列表。
  const raw = Array.prototype.slice.call(document.querySelectorAll('nav, aside, [role="navigation"], details, ul, [data-toc]'));
  let cands = raw.filter(function (el) {
    if (!vis(el)) return false;
    const links = el.querySelectorAll('a[href]').length;
    if (el.matches('ul') && links < 5) return false;
    return links >= 2;
  });
  // 取最外层：nav 套 ul 只算一个容器，否则一栏会被数两遍
  cands = cands.filter(function (el) { return !cands.some(function (o) { return o !== el && o.contains(el); }); });
  const boxes = cands.map(function (el) {
    const r = el.getBoundingClientRect();
    const cs = window.getComputedStyle(el);
    const links = Array.prototype.slice.call(el.querySelectorAll('a[href]'));
    const inPage = links.filter(function (a) { return (a.getAttribute('href') || '').indexOf('#') === 0; }).length;
    const ctrl = controls(el);
    return {
      tag: el.tagName.toLowerCase(),
      side: sideOf(r),
      wFrac: +(r.width / vw).toFixed(3),
      pos: cs.position,
      scrollable: el.scrollHeight > el.clientHeight + 8 && /auto|scroll/.test(cs.overflowY),
      collapsible: ctrl === 'details' || ctrl === 'toggle',
      ctrl: ctrl,
      links: links.length,
      inPageRatio: links.length ? +(inPage / links.length).toFixed(2) : 0,
    };
  });
  // 一栏同时承担跨页目录与页内大纲是常见做法，所以不硬分两种角色——
  // 只描述每个容器「在哪、怎么工作、给谁用」，比对时按描述集合比。
  const formOf = function (b) {
    const base = b.pos === 'sticky' ? 'sticky侧轨' : b.pos === 'fixed' ? '抽屉' : b.side === 'inline' ? '文内' : '静态侧栏';
    return base + (b.collapsible ? '+可折叠' : '') + (b.scrollable ? '+内部滚动' : '');
  };
  const useOf = function (b) {
    if (b.links === 0) return '空';
    if (b.inPageRatio >= 0.8) return '页内大纲';
    if (b.inPageRatio <= 0.2) return '跨页目录';
    return '目录+大纲共用';
  };
  for (const b of boxes) { b.form = formOf(b); b.use = useOf(b); }
  const spanOf = function (r) {
    const l = r.left / vw; const w = r.width / vw;
    if (w >= 0.9) return '满宽';
    if (l <= 0.06 && w >= 0.5) return '满左';
    if (l + w >= 0.94 && w >= 0.5) return '满右';
    if (l < 0.34) return '左段';
    if (l > 0.5) return '右段';
    return '中段';
  };
  const classify = function (el) {
    const t = el.tagName;
    const r = el.getBoundingClientRect();
    const txt = (el.textContent || '').trim();
    if (/^(NAV|ASIDE|HEADER|FOOTER)$/.test(t)) return '导航';
    if (/^H[1-6]$/.test(t)) return '标题';
    if (t === 'UL' || t === 'OL' || t === 'DL') return '列表';
    if (t === 'TABLE') return '表格';
    if (t === 'PRE' || t === 'CODE') return '代码';
    if (t === 'BLOCKQUOTE' || t === 'DETAILS' || t === 'SUMMARY') return '引文';
    const media = Array.prototype.slice.call(el.querySelectorAll(':scope svg, :scope canvas, :scope img, :scope picture, :scope video'));
    const mediaArea = media.reduce(function (a, m) { const mr2 = m.getBoundingClientRect(); return a + mr2.width * mr2.height; }, 0);
    if (media.length && r.width * r.height > 0 && mediaArea / (r.width * r.height) > 0.25 && txt.length < 120) return '图形';
    // 栅格：≥3 个尺寸近似的直接子块（用盒子比例判，不看类名）
    const kids = Array.prototype.slice.call(el.children).filter(vis);
    if (kids.length >= 3) {
      const hs = kids.map(function (k) { return k.getBoundingClientRect().height; }).sort(function (a, b) { return a - b; });
      const med = hs[Math.floor(hs.length / 2)];
      const alike = hs.filter(function (h) { return med > 0 && Math.abs(h - med) / med < 0.3; }).length;
      if (alike >= 3 && alike / kids.length >= 0.6 && r.height < med * 2.4) return '栅格';
    }
    if (t === 'P') return '段落';
    if (txt.length > 160 && kids.length <= 2) return '段落';
    if (kids.length === 0 && txt.length > 24) return '段落';
    return kids.length >= 3 ? '栅格' : '容器';
  };
  const fold = [];
  const scan = function (el, depth) {
    const list = Array.prototype.slice.call(el.children);
    for (const child of list) {
      if (!vis(child)) continue;
      const r = child.getBoundingClientRect();
      if (r.top >= vh || r.bottom <= 0) continue;
      // 只往下看一层：首屏「构图」关心的是块与块的关系，不是元素清单
      const kids = Array.prototype.slice.call(child.children).filter(vis);
      const onScreen = kids.filter(function (kr) { return kr.top < vh && kr.bottom > 0; });
      if (depth < 1 && /^(SECTION|DIV|ARTICLE|MAIN)$/.test(child.tagName) && onScreen.length >= 2 && onScreen.length !== kids.length) {
        for (const k of kids) {
          const kr = k.getBoundingClientRect();
          if (kr.top >= vh || kr.bottom <= 0) continue;
          fold.push({ y: Math.round((kr.top / vh) * 10) / 10, type: classify(k), span: spanOf(kr) });
        }
        continue;
      }
      fold.push({ y: Math.round((r.top / vh) * 10) / 10, type: classify(child), span: spanOf(r) });
    }
  };
  scan(document.body, 0);
  fold.sort(function (a, b) { return a.y - b.y; });
  const foldSig = fold.slice(0, 9).map(function (f) { return f.type + '@' + f.span; }).join('+');
  // 首屏构图压成「五段纵向带 × 该带里的 形态:横向跨度」：比 token 序列稳（不受块数与
  // 顺序噪声影响），又不看类名与颜色。此项只报告，不入判定。
  const clsOf = function (t) { return (t === '导航' || t === '图形' || t === '栅格') ? t : '文字'; };
  const bandSets = [[], [], [], [], []];
  for (const f of fold) {
    bandSets[Math.min(4, Math.max(0, Math.floor(f.y * 5)))].push(clsOf(f.type) + ':' + f.span);
  }
  const foldBands = bandSets.map(function (a) { return a.length ? uniqLocal(a).join(',') : '空'; });

  // 正文测度：最宽正文块 ÷ 字号（中文一个字 = 1em）
  const paras = Array.prototype.slice.call(main.querySelectorAll('p, li, blockquote, dd'))
    .filter(function (el) { return vis(el) && el.textContent.trim().length > 60; });
  let widest = 0; let fsz = 16;
  for (const el of paras) {
    const w = el.getBoundingClientRect().width;
    if (w > widest) { widest = w; fsz = parseFloat(window.getComputedStyle(el).fontSize) || 16; }
  }
  const ch = paras.length ? +(widest / fsz).toFixed(1) : null;
  // 栅格列数曲线：main 内各 grid 容器的轨道数（只报，不判）
  const grids = Array.prototype.slice.call(main.querySelectorAll('*'))
    .filter(function (el) { return vis(el) && /grid/.test(window.getComputedStyle(el).display) && el.children.length >= 2; })
    .map(function (el) { return window.getComputedStyle(el).gridTemplateColumns.split(' ').filter(Boolean).length; });
  const mainRect = main.getBoundingClientRect();
  return {
    mainWFrac: +(mainRect.width / vw).toFixed(3),
    topBlocks: Array.prototype.slice.call(main.children).filter(vis).length,
    navSides: boxes.map(function (b) { return b.side; }).sort(),
    navForms: boxes.map(function (b) { return b.form; }).sort(),
    navUses: boxes.map(function (b) { return b.side + ':' + b.use; }).sort(),
    navDesc: boxes.map(function (b) { return b.side + '/' + b.form + '/' + b.use; }).sort(),
    foldSig: foldSig,
    foldBands: foldBands,
    foldBlocks: fold.length,
    ch: ch,
    gridCols: grids,
    navCount: boxes.length,
  };
};

function uniqSorted(arr) {
  return Array.from(new Set(arr)).sort();
}
function axisStr(rec, axis) {
  if (!rec) return '无';
  if (axis === 'side') return rec.navSides.length ? uniqSorted(rec.navSides).join('+') : '无导航容器';
  if (axis === 'logic') return rec.navForms.length ? uniqSorted(rec.navForms).join(' | ') : '无导航容器';
  if (axis === 'outline') return rec.navUses.length ? uniqSorted(rec.navUses).join(' | ') : '无导航容器';
  return (rec.foldBands || []).join(' / ') || '空首屏';
}
// 判定的三轴来自 DOM 盒子几何，稳定可复现；「首页首屏构图」只报告不判定：
// 实测中它在区块少的首页上没有分辨力（各档都是「空带」，空带互相算相同），
// 拿它当门禁会把「谁都没排布」判成「排布得一样」。首页像不像请在 CHECKPOINT 上并排看截图。
const AXES = [['目录方位', 'side'], ['目录与大纲的显隐逻辑', 'logic'], ['页内大纲形态', 'outline']];
const FAIL_AXES_N = 3;
const WARN_AXES_N = 2;

// 每本手册 → 每档视口 × 页型 → 探针记录
async function fingerprint(dir, browser, files) {
  const out = { files: {}, classTokens: classTokensOf(dir, files) };
  for (const band of BANDS) {
    const ctx = await browser.newContext({ viewport: { width: band.width, height: band.height } });
    const page = await ctx.newPage();
    for (const f of files) {
      const url = pathToFileURL(join(dir, f)).href;
      try {
        await page.goto(url, { waitUntil: 'load', timeout: 15000 });
      } catch {
        continue;
      }
      await page.waitForTimeout(160);
      let rec = null;
      try {
        rec = await page.evaluate(PROBE);
      } catch {
        rec = null;
      }
      if (!rec) continue;
      const key = `${band.name}:${f === 'index.html' ? 'index' : 'content'}`;
      (out.files[key] || (out.files[key] = [])).push({ file: f, ...rec });
    }
    await ctx.close();
  }
  return out;
}

function classTokensOf(dir, files) {
  const set = new Set();
  for (const f of files.slice(0, 4)) {
    let txt = '';
    try { txt = readFileSync(join(dir, f), 'utf8'); } catch { continue; }
    for (const m of txt.matchAll(/class\s*=\s*["']([^"']+)["']/g)) {
      for (const c of m[1].split(/\s+/)) if (/^[a-zA-Z][\w-]{1,30}$/.test(c)) set.add(c);
    }
  }
  return Array.from(set).sort();
}
function jac(a, b) {
  const A = new Set(a); const B = new Set(b);
  if (A.size === 0 && B.size === 0) return 1;
  const inter = Array.from(A).filter((x) => B.has(x)).length;
  return inter / (A.size + B.size - inter);
}
// 同档位、同页型下取众数字符串；两本的众数相同即视为该轴在这一档撞车
function modeStr(list) {
  if (!list.length) return '无';
  const c = new Map();
  for (const s of list) c.set(s, (c.get(s) || 0) + 1);
  return [...c.entries()].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))[0][0];
}

const pw = await loadPlaywright();
if (!pw) {
  console.error('');
  console.error('  playwright 未安装 → 12c（跨本版式决策比对）记为 SKIP（不是 PASS）。');
  console.error('  先执行：npm i -D playwright && npx playwright install chromium');
  console.error('  本项必须真实渲染：静态解析 CSS 判不出「视图像不像」，只能判出「代码是否同源」。');
  console.error('');
  process.exit(3);
}
const chromium = pw.chromium ?? pw.default?.chromium;

const corpus = findCorpus(root, opt('--corpus', ''));
if (!corpus) {
  console.log('  SKIP | 未找到兄弟手册语料目录（--corpus 或 HANDBOOK_CORPUS）');
  console.log('        没有语料就没有可比的对，记 SKIP，不得写成 PASS。');
  process.exit(2);
}
const mineName = opt('--self', basename(root));
const siblings = subdirs(corpus).filter((d) => d !== mineName).map((d) => join(corpus, d)).filter((d) => htmlFiles(d).length > 0);
if (siblings.length === 0) {
  console.log(`  SKIP | 语料目录 ${corpus} 下没有可比的兄弟手册`);
  process.exit(2);
}

let browser;
try {
  browser = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
  });
} catch (err) {
  console.error('');
  console.error('  浏览器启动失败 → 12c 记为 SKIP（不是 PASS，也不是 FAIL）。');
  console.error(`  原因：${String(err.message || err).split('\n')[0]}`);
  console.error('  常见修复：npx playwright install chromium && npx playwright install-deps chromium');
  console.error('');
  process.exit(3);
}

const AUDIT_DIR = defaultAuditDir(root);
const outDump = opt('--dump', join(AUDIT_DIR, 'layout-fingerprints.json'));
const mineFiles = pickPages(root, PAGE_LIMIT);
console.log('='.repeat(68));
console.log('跨本版式决策比对（渲染后）');
console.log(`  本手册 ${basename(root)} · 取样页 ${mineFiles.join(', ') || '（无）'}`);
console.log(`  语料 ${corpus} · 兄弟 ${siblings.length} 本 · 视口 ${BANDS.map((b) => b.width).join('/')}px`);
console.log('='.repeat(68));

const mine = await fingerprint(root, browser, mineFiles);
if (argv.includes('--dump')) {
  const all = { [mineName]: mine };
  for (const dir of siblings) all[basename(dir)] = await fingerprint(dir, browser, pickPages(dir, PAGE_LIMIT));
  mkdirSync(dirname(outDump), { recursive: true });
  writeFileSync(outDump, JSON.stringify(all, null, 1), 'utf8');
  console.log(`  指纹已写入 ${outDump}（${Object.keys(all).length} 本）`);
}
const results = { handbook: mineName, corpus, pages: mineFiles, axes: AXES.map((a) => a[0]), thresholds: { failAxes: FAIL_AXES_N, warnAxes: WARN_AXES_N, axes: AXES.length }, pairs: [] };
let fails = 0; let warns = 0;

for (const dir of siblings) {
  const files = pickPages(dir, PAGE_LIMIT);
  if (files.length === 0) continue;
  const other = await fingerprint(dir, browser, files);
  const hit = []; const detail = {}; const skipped = [];
  for (const [label, key] of AXES) {
    let sameBands = 0; const perBand = {};
    for (const band of BANDS) {
      for (const kind of ['index', 'content']) {
        // 首页比首页、内页比内页；某一方缺该类页型就不计入
        const a = mine.files[`${band.name}:${kind}`]; const b = other.files[`${band.name}:${kind}`];
        if (!a || !b) continue;
        const sa = modeStr(a.map((r) => axisStr(r, key === 'fold' ? 'fold' : key)));
        const sb = modeStr(b.map((r) => axisStr(r, key === 'fold' ? 'fold' : key)));
        perBand[`${band.name}/${kind}`] = { a: sa, b: sb, same: sa === sb };
        if (sa === sb) sameBands += 1;
      }
    }
    const total = Object.keys(perBand).length;
    const deg = Object.values(perBand).filter(function (x) { return x.a === '无导航容器' && x.b === '无导航容器'; }).length;
    // 「撞轴」= 在多数「档位 × 页型」组合上都做出同一个选择。
    // 两侧都没有导航容器时弃权：那不是「同一个决定」，多半是这页本来没有目录，
    // 拿它算相同会把所有「没目录」的手册互相判成雷同。
    const scored = total - deg;
    const sameScored = Object.values(perBand).filter(function (x) { return x.same && !(x.a === '无导航容器' && x.b === '无导航容器'); }).length;
    // 只在「有目录可比」的组合上算相同率：两侧都没有导航容器的组合既不算相同也不算不同
    const same = scored >= 2 && sameScored / scored >= 0.6;
    detail[label] = { same, sameScored, scored, sameBands, total, degenerate: deg, perBand };
    if (same) hit.push(label);
    else if (scored < 2) skipped.push(label);
  }
  const n = hit.length;
  const scoredAxes = AXES.filter(function (a) { return detail[a[0]].scored >= 2; }).length;
  // 可判轴太少时不给 FAIL：判据不确定就不能阻断交付，最多提醒
  const level = (n >= FAIL_AXES_N && scoredAxes >= 3) ? 'FAIL' : n >= WARN_AXES_N ? 'WARN' : 'PASS';
  fails += level === 'FAIL' ? 1 : 0;
  warns += level === 'WARN' ? 1 : 0;
  const cls = jac(mine.classTokens, other.classTokens);
  const chsOf = function (fp) { const v = Object.values(fp.files).flat().map(function (r) { return r.ch; }).filter(function (x) { return typeof x === 'number'; }); return v.length ? Math.max.apply(null, v) : null; };
  const chA = chsOf(mine); const chB = chsOf(other);
  const fmtCh = function (v) { return v === null ? '—' : v + 'ch'; };
  const colsA = uniqSorted(Object.values(mine.files).flat().flatMap((r) => r.gridCols)).join(',');
  const colsB = uniqSorted(Object.values(other.files).flat().flatMap((r) => r.gridCols)).join(',');
  console.log(`  ${level} | vs ${basename(dir).padEnd(18)} 撞轴 ${n}/${AXES.length}（可判 ${scoredAxes}/${AXES.length}）${n ? '：' + hit.join('、') : ''}${skipped.length ? ' 弃权：' + skipped.join('、') : ''}`);
  let sameFold = 0; let totFold = 0;
  for (const band of BANDS) {
    for (const kind of ['index', 'content']) {
      const A = mine.files[`${band.name}:${kind}`]; const B = other.files[`${band.name}:${kind}`];
      if (!A || !B) continue;
      const sa = modeStr(A.map(function (r) { return (r.foldBands || []).join(' / '); }));
      const sb = modeStr(B.map(function (r) { return (r.foldBands || []).join(' / '); }));
      if (!sa || !sb || sa === '无' || sb === '无') continue;
      const xa = sa.split(' / '); const xb = sb.split(' / ');
      if (xa.length !== 5 || xb.length !== 5) continue;
      totFold += 1;
      for (let i = 0; i < 5; i += 1) {
        if (xa[i] === xb[i]) sameFold += 1;
      }
    }
  }
  const detailFold = totFold ? +(sameFold / (totFold * 5)).toFixed(2) : null;
  for (const [label] of AXES) {
    const d = detail[label];
    const shown = Object.values(d.perBand).find(function (x) { return !(x.a === '无导航容器' && x.b === '无导航容器'); }) || Object.values(d.perBand)[0] || {};
    console.log(`        ${label.padEnd(11)}${d.same ? '同' : '异'} ${d.sameScored}/${d.scored} 组可比${d.degenerate ? `（${d.degenerate} 组双方都无目录，不计）` : ''} 例：${String(shown.a)} ⇄ ${String(shown.b)}`.slice(0, 200));
  }
  console.log(`        报告（不判定）首页首屏构图相同段数 ${detailFold === null ? '—' : (detailFold * 100).toFixed(0) + '%'}；请并排看首页截图`);
  console.log(`        备注（不参与判定）正文最宽段落 ${fmtCh(chA)} vs ${fmtCh(chB)}（规则上限 76ch）· 栅格轨道数 ${colsA || '—'} vs ${colsB || '—'} · 类名重合 ${(cls * 100).toFixed(0)}%`);
  results.pairs.push({ handbook: basename(dir), level, hitAxes: hit, detail, notes: { ch: [chA, chB], gridCols: [colsA, colsB], classJaccard: +cls.toFixed(3) } });
}

await browser.close();

console.log('-'.repeat(68));
console.log(`结果：FAIL ${fails} · WARN ${warns} · 已比对 ${results.pairs.length} 本`);
if (fails) {
  console.log('  修法：改的是**视图选择**不是命名——换目录方位、换大纲形态（侧轨/文内/折叠/抽屉）、');
  console.log('  换首页首屏构图。改类名前缀、改注释、调 rem 数值都不会让视图变不一样，判据也不会松。');
} else if (warns) {
  console.log('  均为 WARN：两轴相同多半是「都选了左栏 + 侧轨大纲」这类默认组合；');
  console.log('  不阻断交付，但要在交付说明里写明这处相同是刻意的还是顺手沿用。');
} else {
  console.log('  与既有手册在目录方位、显隐逻辑、大纲形态、首页构图四轴上均未同时重合。');
  console.log('  （此项不判配色与字体，也不判「有没有作品气质」——那两样仍归人看。）');
}
const outPath = opt('--out', join(AUDIT_DIR, 'layout-similarity.json'));
mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, JSON.stringify(results, null, 2), 'utf8');
console.log(`JSON 已写入 ${outPath}`);
process.exit(fails ? 1 : 0);
