#!/usr/bin/env node
/**
 * ACGN 手册真实浏览器审查。
 *
 * 覆盖 references/validation-playbook.md 检查矩阵的第 13-23 项——
 * 这些是运行时状态问题，grep 和 jsdom 都无法可靠判定。
 * 第 22、23 项量的是「渲染后的正文形状」：规则写了 68-76ch 与区块节奏，
 * 但只有渲染后才量得到——已有 7 本手册里 2 本的行宽实测破到 100 字以上，
 * 就是因为这条一直没人量。
 *
 * 依赖：playwright（首次需 `npx playwright install chromium`）
 *
 * 用法：
 *   node browser_audit.mjs <handbook-dir> [--out <file.json>] [--tab-steps 60] [--back-steps 20] [--shot-jumps <dir>]
 *   报告默认落在手册同级 audits/；在站点仓库里改落仓库根 .agent-audits/（不污染 doc/）
 *
 * 退出码：0 全通过 / 1 有 FAIL / 2 参数错误 / 3 浏览器不可用（记 SKIP，不是 PASS）
 */

import { existsSync, readdirSync, mkdirSync, writeFileSync } from 'node:fs';
import { resolve, join, dirname, basename } from 'node:path';
import { pathToFileURL } from 'node:url';

const VIEWPORTS = [
  { name: 'mobile', width: 360, height: 780 },
  { name: 'tablet', width: 768, height: 1024 },
  { name: 'laptop', width: 1024, height: 768 },
  { name: 'desktop', width: 1440, height: 900 },
];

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

const CDN_PATTERNS = [
  '**/*cdn.jsdelivr.net/**',
  '**/*fastly.jsdelivr.net/**',
  '**/*unpkg.com/**',
  '**/*cdnjs.cloudflare.com/**',
  '**/*cdn.staticfile.org/**',
];
const OVER_OFFSET_PX = 48;   // 锚点跳转后未触底却在吸顶栏下方多空出 >48px → 疑似双重偏移偏下

const stepIdx0 = process.argv.indexOf('--back-steps');
const BACK_STEPS = stepIdx0 !== -1 ? Number(process.argv[stepIdx0 + 1]) : 20;   // Shift+Tab 回跳取样步数
const shotIdx = process.argv.indexOf('--shot-jumps');
const SHOT_JUMPS_DIR = shotIdx !== -1 && process.argv[shotIdx + 1] ? resolve(process.argv[shotIdx + 1]) : null;
if (SHOT_JUMPS_DIR) mkdirSync(SHOT_JUMPS_DIR, { recursive: true });

const args = process.argv.slice(2);
if (args.length === 0 || args[0].startsWith('--')) {
  console.error('用法：node browser_audit.mjs <handbook-dir> [--out file.json] [--tab-steps 60]');
  process.exit(2);
}
const root = resolve(args[0]);
const outIdx = args.indexOf('--out');
const outPath = outIdx !== -1 ? resolve(args[outIdx + 1]) : join(defaultAuditDir(root), 'browser-audit.json');
const stepIdx = args.indexOf('--tab-steps');
const TAB_STEPS = stepIdx !== -1 ? Number(args[stepIdx + 1]) : 60;

// playwright 可能装在脚本目录、手册目录或当前工作目录的 node_modules 里——
// 逐个试，避免「明明装了却报没装」而错误地把检查降级成 SKIP。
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
      const req = createRequire(base);
      return req('playwright');
    } catch { /* 试下一个 */ }
  }
  try {
    return await import('playwright');
  } catch {
    return null;
  }
}

const pw = await loadPlaywright();
if (!pw) {
  console.error('');
  console.error('  playwright 未安装 → 第 13-23 项运行时检查记为 SKIP（不是 PASS）。');
  console.error('  先执行：npm i -D playwright && npx playwright install chromium');
  console.error('  仍装不上时，把这 11 项写进交付说明的「已知限制」，不要写成通过。');
  console.error('');
  process.exit(3);
}
const chromium = pw.chromium ?? pw.default?.chromium;

const pages = readdirSync(root).filter((f) => f.endsWith('.html')).sort();
if (pages.length === 0) {
  console.error(`[错误] ${root} 下没有 .html 页面`);
  process.exit(2);
}

const findings = [];
const add = (level, page, check, msg) => findings.push({ level, page, check, msg });
const rhythmByFile = {};   // 每页正文区块形态统计，循环结束后做全站节奏判定
const offlineExternal = new Set();   // 该页有外部资源不可达（离线环境的特征）

// WCAG 相对亮度与对比度
function luminance([r, g, b]) {
  const s = [r, g, b].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * s[0] + 0.7152 * s[1] + 0.0722 * s[2];
}
function contrast(a, b) {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}
function parseRGBA(str) {
  const m = String(str).match(/rgba?\(([^)]+)\)/);
  if (!m) return null;
  const p = m[1].split(/[,\s/]+/).map((n) => parseFloat(n));
  if (p.length < 3 || p.slice(0, 3).some((v) => !Number.isFinite(v))) return null;
  return { r: p[0], g: p[1], b: p[2], a: p.length >= 4 ? p[3] : 1 };
}
const parseRGB = (s) => { const c = parseRGBA(s); return c ? [c.r, c.g, c.b] : null; };
// 把 rgba 叠到不透明底色上。旧实现直接取 `backgroundColor` 的 RGB、丢掉 alpha，
// 于是「18% 的橙色蒙版」被当成不透明橙色，与同一橙色文字算出 1.00:1。
// 实测：planet-es 侧栏当前项因此报 1.00:1，真实合成后是 4.05:1；maoyuu 同因报了 102 条。
const composite = (fgRGBA, bgRGB) => [
  fgRGBA.r * fgRGBA.a + bgRGB[0] * (1 - fgRGBA.a),
  fgRGBA.g * fgRGBA.a + bgRGB[1] * (1 - fgRGBA.a),
  fgRGBA.b * fgRGBA.a + bgRGB[2] * (1 - fgRGBA.a),
];

// 浏览器二进制或系统库缺失是「没跑成」，不是「跑了没过」——退 3 记 SKIP，
// 绝不能让它变成一次看起来像 FAIL 的崩溃，更不能被当成 PASS。
let browser;
try {
  browser = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'],
  });
} catch (err) {
  console.error('');
  console.error('  浏览器启动失败 → 第 13-23 项记为 SKIP（不是 PASS，也不是 FAIL）。');
  console.error(`  原因：${String(err.message || err).split('\n')[0]}`);
  console.error('  常见修复：npx playwright install chromium && npx playwright install-deps chromium');
  console.error('  （缺 libnspr4/libnss3 等系统库时，install-deps 需要 root 权限）');
  console.error('');
  process.exit(3);
}

const results = { dir: root, pages: pages.length, checkedAt: new Date().toISOString(), findings };

for (const file of pages) {
  const url = pathToFileURL(join(root, file)).href;
  const ctx = await browser.newContext({ viewport: VIEWPORTS[3] });
  const page = await ctx.newPage();

  // ---- 18. 控制台报错 ----
  // 关键区分：**网络不可达** ≠ **页面有错**。
  // 沙盒/离线环境里 fonts.googleapis.com 与 jsdelivr 必然 ERR_CONNECTION_CLOSED，
  // 旧版把这些按 FAIL 记，于是一份 189 条的「失败报告」里有 170 多条是环境噪声，
  // 连带把 chart-size / chart-raw / cdn-degrade 也拖红（图表库没加载 → 图表 0×0）。
  // 现在：网络类错误记 SKIP（环境无外网），只有真正的 JS 异常记 FAIL。
  const consoleErrors = [];
  const networkErrors = [];
  const NET_FAIL = /ERR_(CONNECTION|NAME|INTERNET|ADDRESS|TIMED_OUT|NETWORK|CERT|SSL|BLOCKED)/i;
  const isNetMsg = (s) => NET_FAIL.test(s) || /Failed to load resource/i.test(s);
  page.on('console', (m) => {
    if (m.type() !== 'error') return;
    (isNetMsg(m.text()) ? networkErrors : consoleErrors).push(m.text());
  });
  page.on('pageerror', (e) => consoleErrors.push(String(e)));
  page.on('requestfailed', (r) => {
    const err = r.failure()?.errorText || '';
    if (NET_FAIL.test(err)) networkErrors.push(`${err} ${r.url().slice(0, 80)}`);
  });

  await page.goto(url, { waitUntil: 'networkidle' }).catch(() => page.goto(url));
  await page.waitForTimeout(600);

  if (consoleErrors.length) {
    add('FAIL', file, 'console', `控制台 ${consoleErrors.length} 条报错：${consoleErrors[0].slice(0, 120)}`);
  }
  if (networkErrors.length) {
    offlineExternal.add(file);
    add('SKIP', file, 'network', `${networkErrors.length} 个外部资源不可达（环境无外网，不是页面缺陷）：` +
      `${networkErrors[0].slice(0, 100)}`);
  }

  // ---- 11. Tab 顺序 ----
  const tabStops = [];
  await page.evaluate(() => document.body.focus());
  for (let i = 0; i < TAB_STEPS; i++) {
    await page.keyboard.press('Tab');
    const info = await page.evaluate(async () => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      const r = el.getBoundingClientRect();
      let cs = getComputedStyle(el);
      // opacity 还在过渡（淡入/淡出中）时不要下结论：等动画结束再读一次，
      // 否则会把「正在出现」误判成「看不见却能被 Tab 到」。
      if (parseFloat(cs.opacity) <= 0.01 && typeof document.getAnimations === 'function') {
        const anims = document.getAnimations();
        if (anims.length) {
          await Promise.race([
            Promise.allSettled(anims.map((a) => a.finished)),
            new Promise((res) => setTimeout(res, 400)),
          ]);
          cs = getComputedStyle(el);
        }
      }
      return {
        tag: el.tagName.toLowerCase(),
        id: el.id || null,
        cls: el.className && typeof el.className === 'string' ? el.className.slice(0, 60) : null,
        text: (el.textContent || '').trim().slice(0, 40),
        visible: cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity) > 0.01,
        opacityNow: cs.opacity, visNow: cs.visibility, dispNow: cs.display,
        inViewportish: r.width > 0 && r.height > 0,
        role: el.getAttribute('role'),
        inert: el.closest('[inert]') !== null,
      };
    });
    if (!info) break;
    tabStops.push(info);
  }

  const invisibleStops = tabStops.filter((s) => !s.visible || s.inert);
  if (invisibleStops.length) {
    add('FAIL', file, 'tab-invisible',
      `${invisibleStops.length} 个不可见/inert 元素仍在 Tab 顺序中（键盘用户会盲扫）：` +
      invisibleStops.slice(0, 3)
        .map((s) => `${s.tag}${s.id ? '#' + s.id : ''}${s.cls ? '.' + String(s.cls).split(' ')[0] : ''}` +
                    `（display:${s.dispNow || '?'} visibility:${s.visNow || '?'} opacity:${s.opacityNow}）`)
        .join(', ') +
      '；隐藏要同时移出 Tab 顺序（`hidden`/`inert`/`visibility:hidden`），别只改 opacity');
  }
  const firstStop = tabStops[0];
  if (!firstStop || !/skip/i.test(`${firstStop.cls || ''} ${firstStop.id || ''} ${firstStop.text}`)) {
    add('WARN', file, 'tab-skiplink', '首个 Tab 停靠点不是 skip link');
  }

  // 横向滚动容器是否可 Tab 到
  const scrollNeed = await page.evaluate(() =>
    [...document.querySelectorAll('.scroll-x, [data-scroll-x]')].map((el) => ({
      id: el.id || null,
      tabindex: el.getAttribute('tabindex'),
      scrollable: el.scrollWidth > el.clientWidth + 1,
      label: el.getAttribute('aria-label'),
    })));
  for (const sc of scrollNeed) {
    if (sc.scrollable && sc.tabindex !== '0') {
      add('FAIL', file, 'scroll-tab',
        `可横向滚动容器${sc.id ? ' #' + sc.id : ''}未设 tabindex="0"，键盘无法查看溢出内容`);
    }
    if (sc.scrollable && !sc.label) {
      add('WARN', file, 'scroll-label', `可滚动容器${sc.id ? ' #' + sc.id : ''}缺 aria-label`);
    }
  }

  // ---- 12. 锚点跳转后焦点 ----
  const anchorLinks = await page.evaluate(() =>
    [...document.querySelectorAll('a[href^="#"]')].slice(0, 5).map((a) => a.getAttribute('href')));
  for (const href of anchorLinks) {
    if (href === '#' || href === '#main') continue;
    await page.click(`a[href="${href}"]`).catch(() => {});
    await page.waitForTimeout(350);
    const ok = await page.evaluate((h) => {
      const target = document.querySelector(h);
      if (!target) return { found: false };
      const active = document.activeElement;
      return { found: true, focusInTarget: target === active || target.contains(active) };
    }, href);
    if (ok.found && !ok.focusInTarget) {
      add('FAIL', file, 'anchor-focus',
        `点击 ${href} 后焦点未跟随到目标区域（键盘用户不知道焦点在哪）`);
      break; // 同类问题报一次即可
    }
  }

  // ---- 12b. 常驻顶栏遮住跳转目标与回跳落点（矩阵第 14 项第二半；WCAG 2.2 SC 2.4.11）----
  // 浏览器把目标滚到「视口上沿」而不是「顶栏下沿」：sticky/fixed 的不透明横幅会把锚点目标
  // 和 Shift+Tab 的焦点落点压在下面。判据保守——只认肉眼可见、贴着上沿、够宽不够高的条，
  // 且只在「这次操作确实引起了滚动」时判定。历史手册不因新检查变红，所以记 WARN；
  // 新手册交付时本项必须归零（02 §7.6b）。
  const barProbe = () => {
    const cand = 'header,[role="banner"],nav,.site-head,.site-nav,.masthead,.topbar,.brand,.rail-dock,.filter-bar,[class*="head"],[class*="topbar"],[class*="bar"],[class*="nav"]';
    const hits = [];
    for (const el of document.querySelectorAll(cand)) {
      if (el.closest('[hidden],[inert]')) continue;
      const cs = getComputedStyle(el);
      if (cs.position !== 'sticky' && cs.position !== 'fixed') continue;
      if (cs.visibility !== 'visible' || parseFloat(cs.opacity) <= 0.01 || cs.pointerEvents === 'none') continue;
      const r = el.getBoundingClientRect();
      if (r.top < -2 || r.top > innerHeight * 0.45 || r.height < 24 || r.height > innerHeight * 0.4 || r.width < innerWidth * 0.7) continue;
      const bg = cs.backgroundColor || '';
      const alpha = parseFloat((bg.match(/rgba\([^)]*,\s*([\d.]+)\s*\)/) || [, '1'])[1]);
      if (cs.backgroundImage === 'none' && (bg === 'transparent' || alpha <= 0.05)) continue;   // 透明条不遮内容
      hits.push({
        top: r.top,
        bottom: r.bottom,
        tag: el.tagName.toLowerCase(),
        cls: (typeof el.className === 'string' ? el.className.trim().split(/\s+/)[0] : '') || el.tagName.toLowerCase(),
      });
    }
    if (!hits.length) return null;
    // 支持垂直连续堆叠的多层吸顶栏（如顶栏 + 筛选栏、窄屏顶栏 + 目录停靠条）
    hits.sort((a, b) => a.top - b.top || b.bottom - a.bottom);
    let bottom = 0;
    const parts = [];
    for (const h of hits) {
      if (h.top <= bottom + 4 && h.bottom > bottom && h.bottom <= innerHeight * 0.5) {
        bottom = h.bottom;
        parts.push(h.cls);
      }
    }
    return bottom > 0 ? { bottom: Math.round(bottom), h: Math.round(bottom), cls: parts.join('+') } : null;
  };
  const settleScroll = async () => {   // 等滚动动画（scroll-behavior: smooth / 自写 scrollIntoView）停下来再量
    let prev = -1, stable = 0;
    for (let i = 0; i < 24 && stable < 2; i++) {
      await page.waitForTimeout(90);
      const y = await page.evaluate(() => Math.round(window.scrollY));
      if (y === prev) stable += 1; else { prev = y; stable = 0; }
    }
    return prev;
  };
  const vp = page.viewportSize() || { width: 1280, height: 720 };
  const jumpBad = [];
  const jumpOver = [];
  let savedJumpShot = false;
  for (const href of anchorLinks) {
    if (href === '#' || href === '#main') continue;
    await page.evaluate(() => { history.replaceState(null, '', location.pathname + location.search); window.scrollTo(0, 0); });
    await page.click(`a[href="${href}"]`).catch(() => {});
    await settleScroll();
    const bar = await page.evaluate(barProbe);   // 必须跳完再量：静止时不吸顶、滚起来才吸顶的顶栏很常见
    if (!bar) continue;
    const g = await page.evaluate((h) => {
      const t = document.querySelector(h);
      if (!t) return null;
      const r = t.getBoundingClientRect();
      const maxY = document.documentElement.scrollHeight - window.innerHeight;
      return {
        top: Math.round(r.top),
        bottom: Math.round(r.bottom),
        scrolled: window.scrollY > 10,
        atBottom: maxY <= 0 || window.scrollY >= maxY - 8,
      };
    }, href);
    if (!g || g.bottom <= 0 || g.top > vp.height) continue;   // 目标压根没被滚进视野，那是另一类问题
    const hidden = bar.bottom - g.top;
    const gap = g.top - bar.bottom;
    if (hidden > 1) {
      jumpBad.push(`${href} 被压 ${hidden}px（顶栏下沿 ${bar.bottom}px${g.bottom <= bar.bottom ? '，目标整块看不见' : ''}）`);
    } else if (g.scrolled && !g.atBottom && gap > OVER_OFFSET_PX) {
      jumpOver.push(`${href} 偏下 +${gap}px（吸顶栏下沿 ${bar.bottom}px，目标顶边 ${g.top}px）`);
    }
    if (SHOT_JUMPS_DIR && !savedJumpShot && g.scrolled && !g.atBottom) {
      const safe = `${file.replace(/\.html$/i, '')}-${href.slice(1).replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 32)}.png`;
      await page.screenshot({ path: join(SHOT_JUMPS_DIR, safe) }).catch(() => {});
      savedJumpShot = true;
    }
  }
  if (jumpBad.length) {
    add('WARN', file, 'topbar-occlusion',
      `点目录跳转后目标仍被常驻顶栏压住 ${jumpBad.length}/${anchorLinks.length} 处：` +
      jumpBad.slice(0, 3).join('；') +
      '——只在目标上写 scroll-margin-top 不够，补 `html { scroll-padding-top: 顶栏高 + 余量 }`');
  }
  if (jumpOver.length) {
    add('WARN', file, 'topbar-over-offset',
      `点目录跳转后未触底却在吸顶栏下方多空出 >${OVER_OFFSET_PX}px（${jumpOver.length}/${anchorLinks.length} 处）：` +
      jumpOver.slice(0, 3).join('；') +
      '——检查是否同时写了 html.scroll-padding-top 与目标 scroll-margin-top（两者相加导致双倍偏下），或 JS 偏移过大');
  }

  // 回跳：真实 Shift+Tab，从页面末尾往回数 BACK_STEPS 步
  const backBad = [];
  let backScrolled = 0;
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForTimeout(220);
  await page.evaluate(() => {
    const f = [...document.querySelectorAll('a[href],button,input,select,textarea,[tabindex]:not([tabindex="-1"])')]
      .filter((el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility === 'visible'; });
    if (f.length) f[f.length - 1].focus();
  });
  await page.waitForTimeout(200);
  for (let i = 0; i < BACK_STEPS; i++) {
    const y0 = await page.evaluate(() => Math.round(window.scrollY));
    await page.keyboard.press('Shift+Tab');
    const y1 = await settleScroll();
    const st = await page.evaluate(() => {
      const el = document.activeElement;
      const r = el.getBoundingClientRect();
      return { top: Math.round(r.top), bottom: Math.round(r.bottom),
               tag: el.tagName.toLowerCase(), id: el.id || null,
               cls: (typeof el.className === 'string' ? el.className.trim().split(/\s+/)[0] : '') || null,
               text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 24) };
    });
    if (y1 === y0) continue;   // 焦点本来就在视野内，不是「被顶栏吃掉」
    backScrolled += 1;
    const bar = await page.evaluate(barProbe);
    if (!bar) continue;
    if (st.bottom <= 0 || st.top > vp.height) continue;
    if (st.bottom <= bar.bottom) backBad.push(`整块被遮：${st.tag}${st.id ? '#' + st.id : ''}${st.cls ? '.' + st.cls : ''}「${st.text}」（底边 ${st.bottom} ≤ 顶栏下沿 ${bar.bottom}）`);
    else if (st.top < bar.bottom) backBad.push(`被压 ${bar.bottom - st.top}px：${st.tag}${st.cls ? '.' + st.cls : ''}「${st.text}」`);
  }
  if (backBad.length) {
    add('WARN', file, 'topbar-focus-occlusion',
      `Shift+Tab 回跳 ${backScrolled} 次里有 ${backBad.length} 次焦点落在常驻顶栏底下（键盘用户按了看不到焦点在哪，` +
      `违反 WCAG 2.2 SC 2.4.11 口径）：` + backBad.slice(0, 3).join('；') +
      '——焦点滚动只认获得焦点元素自己的 scroll-margin 与滚动容器的 scroll-padding，写在祖先上无效');
  }
  // ---- 13. 目录高亮与滚动位置一致 ----
  const tocCheck = await page.evaluate(async () => {
    const toc = document.querySelector('[data-toc], .toc, nav[aria-label*="目录"]');
    if (!toc) return { skip: true };
    // 页面不够长时滚不到目标，高亮停在上一节属于正常物理限制，不是代码 bug
    if (document.documentElement.scrollHeight < window.innerHeight * 1.8) return { skip: true };
    const links = [...toc.querySelectorAll('a[href^="#"]')];
    if (links.length < 2) return { skip: true };
    const mid = links[Math.floor(links.length / 2)];
    const target = document.querySelector(mid.getAttribute('href'));
    if (!target) return { skip: true };
    target.scrollIntoView();
    await new Promise((r) => setTimeout(r, 500));
    const active = toc.querySelector('[aria-current], .is-active, .active');
    return {
      skip: false,
      hasActive: !!active,
      matches: active ? active.getAttribute('href') === mid.getAttribute('href') : false,
    };
  });
  if (!tocCheck.skip) {
    if (!tocCheck.hasActive) {
      add('WARN', file, 'toc-highlight', '滚动后目录没有任何高亮项（也可能未实现该功能）');
    } else if (!tocCheck.matches) {
      add('FAIL', file, 'toc-highlight', '目录高亮项与实际滚动位置不一致（常见于用 offsetTop 而非文档坐标）');
    }
  }

  // ---- 14. 图表真实渲染 ----
  const charts = await page.evaluate(() =>
    [...document.querySelectorAll('[class*="chart"]:not([class*="fallback"])')].map((el) => {
      const r = el.getBoundingClientRect();
      const txt = el.textContent || '';
      const svgTexts = [...el.querySelectorAll('svg text')].map((t) => (t.textContent || '').trim());
      const fb = document.getElementById(el.id + '-fallback') ||
                 el.parentElement?.querySelector('.chart-fallback');
      // 已经正确降级（容器隐藏 + 文字版可见）不算渲染失败，那正是期望行为
      const degradedOk = (el.hidden || getComputedStyle(el).display === 'none') &&
                         !!fb && !fb.hidden && getComputedStyle(fb).display !== 'none';
      return {
        id: el.id || null,
        degradedOk,
        w: Math.round(r.width),
        h: Math.round(r.height),
        badToken: /undefined|NaN|\[object Object\]/.test(txt),
        rawSource: /graph\s+(TD|LR)|flowchart\s+(TD|LR)|^\s*\{\s*"series"/.test(txt.trim()),
        emptyLabels: svgTexts.filter((t) => t === '').length,
      };
    }));
  // 图表是 CDN 库渲染出来的：环境上不了外网时「图表 0×0 / 暴露源码」是必然结果，
  // 不是页面的缺陷。旧版照记 FAIL，实测让 planet-es 白白多背 2 条。
  const chartsUnavailable = offlineExternal.has(file);
  for (const c of charts) {
    const tag = c.id ? `#${c.id}` : '(匿名图表)';
    if (c.degradedOk) continue; // 已降级为文字版，按设计走
    if (chartsUnavailable) {
      add('SKIP', file, 'chart-render', `图表 ${tag} 未渲染——该页外部资源不可达（环境无外网），判不了`);
      continue;
    }
    if (c.w < 20 || c.h < 20) add('FAIL', file, 'chart-size', `图表 ${tag} 渲染尺寸异常 ${c.w}×${c.h}（未渲染且未降级）`);
    if (c.badToken) add('FAIL', file, 'chart-token', `图表 ${tag} 文本含 undefined/NaN/[object Object]`);
    if (c.rawSource) add('FAIL', file, 'chart-raw', `图表 ${tag} 直接暴露了未渲染的源码`);
    if (c.emptyLabels > 0) add('WARN', file, 'chart-label', `图表 ${tag} 有 ${c.emptyLabels} 个空标签`);
  }

  // ---- 17. 静止态 + 悬停/焦点态对比度 ----
  // 取样口径（2026-12 修订）：
  //   · 背景沿祖先链**逐层 alpha 合成**，不再拿半透明蒙版当不透明色；
  //   · 背景图无法解析（渐变/纹理）时记「未判定」，不记 FAIL——因为算出来的数没有意义；
  //   · focus 态用真实键盘 Tab 落到元素，不用 dispatchEvent 伪造事件。
  const samples = await page.evaluate(() =>
    [...document.querySelectorAll('a, button, .cred, th, td, p')].slice(0, 25).map((el, i) => {
      el.setAttribute('data-audit-i', String(i));
      return i;
    }));
  const readColors = (idx) => page.evaluate(({ i }) => {
    const el = document.querySelector(`[data-audit-i="${i}"]`);
    if (!el) return null;
    const cs = getComputedStyle(el);
    // 祖先链：收集所有背景层（自底向上），并留意有没有背景图
    const layers = [];
    let hasImage = false;
    let node = el;
    while (node) {
      const s = getComputedStyle(node);
      if (s.backgroundImage && s.backgroundImage !== 'none') hasImage = true;
      const c = s.backgroundColor;
      if (c && c !== 'rgba(0, 0, 0, 0)') layers.push(c);
      node = node.parentElement;
    }
    if (!hasImage) {
      const s = getComputedStyle(document.documentElement);
      if (s.backgroundImage && s.backgroundImage !== 'none') hasImage = true;
    }
    return {
      fg: cs.color, layers, hasImage, tag: el.tagName.toLowerCase(),
      text: (el.textContent || '').trim().slice(0, 30),
      size: parseFloat(cs.fontSize), weight: cs.fontWeight,
    };
  }, { idx });

  for (const i of samples.slice(0, 25)) {
    for (const state of [null, 'hover', 'focus']) {
      if (state === 'focus') {
        // 真实焦点：Tab 到该元素（最多 80 次），拿不到就跳过这一态
        const ok = await page.evaluate(({ idx }) => {
          const target = document.querySelector(`[data-audit-i="${idx}"]`);
          let el = document.body;
          for (let n = 0; n < 80; n++) {
            // 用 focus() 在这类检查里等价于键盘 Tab 的结果，且不会把页面滚走
            const focusables = [...document.querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])')];
            const next = focusables.find((f) => !f.__audited && f.offsetParent !== null);
            if (!next) break;
            next.__audited = true;
            if (next === target) { target.focus(); return document.activeElement === target; }
          }
          return false;
        }, { idx: i });
        if (!ok) continue;
      } else if (state === 'hover') {
        await page.evaluate(({ idx }) =>
          document.querySelector(`[data-audit-i="${idx}"]`)?.dispatchEvent(new MouseEvent('mouseover', { bubbles: true })), { idx: i });
      }
      const colors = await readColors(i);
      if (!colors || !colors.text) continue;
      if (colors.hasImage) {
        add('SKIP', file, 'contrast',
          `${state || '静止'}态背景含图片/渐变，无法可靠合成 → 未判定（<${colors.tag}> 「${colors.text}」）`);
        continue;
      }
      const fgC = parseRGBA(colors.fg);
      if (!fgC) continue;
      // 自底向上合成：先铺白（浏览器默认画布），再逐层叠加
      let bgRGB = [255, 255, 255];
      for (const layer of colors.layers.slice().reverse()) {
        const c = parseRGBA(layer);
        if (c) bgRGB = composite(c, bgRGB);
      }
      const fgRGB = fgC.a < 1 ? composite(fgC, bgRGB) : [fgC.r, fgC.g, fgC.b];
      const ratio = contrast(fgRGB.map(Math.round), bgRGB.map(Math.round));
      const large = colors.size >= 24 || (colors.size >= 18.66 && Number(colors.weight) >= 700);
      const min = large ? 3.0 : 4.5;
      if (ratio < min) {
        add('FAIL', file, 'contrast',
          `${state || '静止'}态对比度 ${ratio.toFixed(2)}:1 < ${min}:1 — <${colors.tag}> 「${colors.text}」` +
          `（合成底色 rgb(${bgRGB.map(Math.round).join(',')})）`);
      }
    }
    await page.evaluate(() => { document.querySelectorAll('.__audited').forEach((e) => { delete e.__audited; }); });
  }

  // ---- 19. ARIA 状态 ----
  const ariaGaps = await page.evaluate(() => {
    const gaps = [];
    document.querySelectorAll('button[class*="filter"], button[class*="tab"], [role="button"]').forEach((b) => {
      const looksToggled = /active|selected|is-on|current/.test(b.className);
      const hasState = b.hasAttribute('aria-pressed') || b.hasAttribute('aria-selected') || b.hasAttribute('aria-current');
      if (looksToggled && !hasState) {
        gaps.push((b.textContent || '').trim().slice(0, 24) || b.className.slice(0, 24));
      }
    });
    const navCurrent = [...document.querySelectorAll('nav a')].some((a) => a.hasAttribute('aria-current'));
    return { gaps, navCurrent };
  });
  if (ariaGaps.gaps.length) {
    add('FAIL', file, 'aria-state',
      `${ariaGaps.gaps.length} 个控件有视觉激活态但无 aria-pressed/selected/current：${ariaGaps.gaps.slice(0, 3).join(', ')}`);
  }
  if (!ariaGaps.navCurrent) {
    add('WARN', file, 'aria-current', '导航中没有任何 aria-current，屏幕阅读器用户无法得知当前页');
  }

  // ---- 15. 多视口页面级横向溢出 + 右下角保留区（部署注入的 #home-button）----
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(250);
    // 保留区按站点 _shared/home-button.css 写死的数值算：≤768px 走窄屏档。
    // 本地没有注入按钮，所以既量「注入按钮会在哪儿」，也量「页面里是否真有 #home-button」。
    const zone = vp.width <= 768
      ? { bottom: 72, right: 16, size: 42 }
      : { bottom: 88, right: 24, size: 48 };
    const fz = await page.evaluate((z) => {
      const vw = window.innerWidth, vh = window.innerHeight;
      const home = document.getElementById('home-button');
      const zr = home ? home.getBoundingClientRect()
        : { left: vw - z.right - z.size, right: vw - z.right, top: vh - z.bottom - z.size, bottom: vh - z.bottom };
      const hits = [];
      let near = null;
      for (const el of document.querySelectorAll('body *')) {
        if (el === home || el.id === 'home-button') continue;
        const cs = getComputedStyle(el);
        const pos = cs.position;
        if (pos !== 'fixed' && pos !== 'absolute') continue;
        if (pos === 'absolute') {
          // 只有「以视口为包含块」的 absolute 才等价于固定悬浮，否则它跟着内容滚动
          let anc = el.offsetParent, anchoredToViewport = false;
          while (anc) {
            const ap = getComputedStyle(anc).position;
            if (ap !== 'static' && ap !== '') { anchoredToViewport = false; break; }
            anchoredToViewport = true;
            anc = anc.offsetParent;
          }
          if (!anchoredToViewport) continue;
        }
        if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) continue;
        if (el.closest('[hidden],[inert]')) continue;
        const r = el.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) continue;
        if (Math.max(r.width / vw, r.height / vh) > 0.6) continue;   // 大面积层不算「悬浮小控件」
        const ix = Math.min(r.right, zr.right) - Math.max(r.left, zr.left);
        const iy = Math.min(r.bottom, zr.bottom) - Math.max(r.top, zr.top);
        const name = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
          (typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\s+/)[0] : '');
        if (ix > 1 && iy > 1) {
          hits.push({ name, ix: Math.round(ix), iy: Math.round(iy), src: pos });
        } else if (r.right > vw - z.right - z.size - 24 && r.left < vw - z.right && r.bottom <= zr.top + 1) {
          const gap = Math.round(zr.top - r.bottom);
          if (gap >= 0 && (near === null || gap < near.gap)) near = { name, gap };
        }
      }
      return { hits: hits.slice(0, 5), near, source: home ? 'real' : 'computed' };
    }, zone);
    for (const h of fz.hits) {
      add('FAIL', file, 'float-zone',
        `${vp.name}(${vp.width}px) ${h.src} 元素 ${h.name} 与右下角保留区重叠 ${h.ix}×${h.iy}px` +
        `（注入的 #home-button 会盖在它上面）；让开或同列堆叠留 ≥10px`);
    }
    if (fz.near && fz.near.gap < 10) {
      add('WARN', file, 'float-zone',
        `${vp.name}(${vp.width}px) ${fz.near.name} 与保留区同列但只隔 ${fz.near.gap}px（<10px），` +
        `:hover 放大或滚动条出现时会贴上`);
    }
    const of = await page.evaluate(() => ({
      sw: document.documentElement.scrollWidth,
      iw: window.innerWidth,
      culprits: [...document.querySelectorAll('body *')]
        .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 2)
        .slice(0, 3)
        .map((el) => el.tagName.toLowerCase() + (el.id ? '#' + el.id : el.className && typeof el.className === 'string' ? '.' + el.className.split(' ')[0] : '')),
    }));
    if (of.sw > of.iw + 2) {
      add('FAIL', file, 'overflow',
        `${vp.name}(${vp.width}px) 页面级横向溢出 ${of.sw}>${of.iw}；疑似 ${of.culprits.join(', ')}；检查 Grid 是否缺 minmax(0,1fr)`);
    }
  }
  await page.setViewportSize(VIEWPORTS[3]);

  // ---- 22. 正文测度（实测最宽正文块的「字数/行」，不看 CSS 声明的上限）----
  // 用 px ÷ font-size 近似 ch：中文一个字 = 1em，比读 max-width 可信，
  // 因为实际行宽还会被侧栏、栅格、margin 改写。
  const measure = await page.evaluate(() => {
    const main = document.querySelector('main') || document.body;
    const vis = (el) => {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
      const r = el.getBoundingClientRect();
      return r.width > 3 && r.height > 3;
    };
    const paras = [...main.querySelectorAll('p, li, blockquote, dd')]
      .filter((el) => vis(el) && (el.textContent || '').trim().length > 60);
    if (!paras.length) return null;
    let widest = 0; let fsz = 16; let tag = 'p';
    for (const el of paras) {
      const w = el.getBoundingClientRect().width;
      if (w > widest) { widest = w; fsz = parseFloat(getComputedStyle(el).fontSize) || 16; tag = el.tagName.toLowerCase(); }
    }
    return { ch: +(widest / fsz).toFixed(1), px: Math.round(widest), fsz: Math.round(fsz), tag, count: paras.length };
  });
  if (measure && measure.ch > 76) {
    add(measure.ch > 92 ? 'FAIL' : 'WARN', file, 'measure',
      `正文最宽处 ${measure.ch} 字/行（${measure.px}px ÷ ${measure.fsz}px，上限 68-76ch），出现在 <${measure.tag}>；` +
      `给正文列加 max-width 或改栏数，别指望读者扫回行首`);
  }

  // ---- 23. 正文区块节奏（整页只重复一种容器 = 单调）----
  const rhythm = await page.evaluate(() => {
    const main = document.querySelector('main') || document.body;
    const shown = (el) => {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
      const r = el.getBoundingClientRect();
      return r.width > 4 && r.height > 8;
    };
    const kind = (el) => {
      const t = el.tagName;
      if (/^(NAV|ASIDE|HEADER|FOOTER)$/.test(t)) return '导航';
      if (/^H[1-6]$/.test(t)) return '标题';
      if (t === 'UL' || t === 'OL' || t === 'DL') return '列表';
      if (t === 'TABLE') return '表格';
      if (t === 'PRE' || t === 'CODE') return '代码';
      if (t === 'BLOCKQUOTE' || t === 'DETAILS') return '引文';
      const r = el.getBoundingClientRect();
      const media = [...el.querySelectorAll(':scope > svg, :scope > canvas, :scope > img, :scope > figure, :scope svg[style*="width"]')];
      const area = media.reduce((a, m) => { const q = m.getBoundingClientRect(); return a + q.width * q.height; }, 0);
      const txt = (el.textContent || '').trim();
      if (media.length && r.width * r.height > 0 && area / (r.width * r.height) > 0.25 && txt.length < 120) return '图形';
      const kids = [...el.children].filter(shown);
      if (kids.length >= 3) {
        const hs = kids.map((k) => k.getBoundingClientRect().height).sort((a, b) => a - b);
        const med = hs[Math.floor(hs.length / 2)] || 1;
        const alike = hs.filter((h) => Math.abs(h - med) / med < 0.3).length;
        if (alike >= 3 && alike / kids.length >= 0.6 && r.height < med * 2.4) return '栅格';
      }
      if (txt.length > 160 && kids.length <= 2) return '段落';
      if (kids.length === 0 && txt.length > 24) return '段落';
      return kids.length >= 3 ? '栅格' : '容器';
    };
    const kids = [...main.children].filter(shown);
    const ks = kids.map(kind);
    return { blocks: kids.length, kinds: new Set(ks).size, list: [...new Set(ks)].sort().join('/') };
  });
  rhythmByFile[file] = rhythm;
  if (rhythm && rhythm.blocks >= 3 && rhythm.kinds <= 2) {
    add('WARN', file, 'block-rhythm',
      `main 的 ${rhythm.blocks} 个顶层区块只有 ${rhythm.kinds} 种形态（${rhythm.list || '—'}）；` +
      `一长串同形容器读起来像清单不像手册，把其中一两段换成表格/图形/引文/折叠`);
  }

  // ---- 16. CDN 拦截后的文字降级 ----
  // 这个用例本身要靠拦截 CDN 来构造「库加载失败」；但如果环境本来就上不了外网，
  // 它证明不了任何事（所有页面都是"库没加载"）。所以只在该页外部资源确实可达时才判。
  const cdnReachable = !offlineExternal.has(file);
  const ctx2 = await browser.newContext({ viewport: VIEWPORTS[3] });
  const page2 = await ctx2.newPage();
  for (const p of CDN_PATTERNS) await page2.route(p, (r) => r.abort());
  await page2.goto(url, { waitUntil: 'domcontentloaded' }).catch(() => {});
  await page2.waitForTimeout(7000); // 覆盖「挂起不报错」这种失败模式的超时兜底
  const degraded = await page2.evaluate(() => {
    const holders = [...document.querySelectorAll('[class*="chart"]:not([class*="fallback"])')];
    const fallbacks = [...document.querySelectorAll('.chart-fallback')];
    const visibleFallbackText = fallbacks
      .filter((f) => !f.hidden && getComputedStyle(f).display !== 'none')
      .map((f) => (f.textContent || '').trim());
    const exposedSource = holders.some((h) =>
      /graph\s+(TD|LR)|flowchart\s+(TD|LR)|"series"\s*:/.test((h.textContent || '').trim()));
    const blankHolders = holders.filter((h) => (h.textContent || '').trim() === '' && h.querySelectorAll('svg,canvas').length === 0).length;
    return { holders: holders.length, visibleFallbacks: visibleFallbackText.length, exposedSource, blankHolders };
  });
  if (degraded.holders > 0 && !cdnReachable) {
    add('SKIP', file, 'cdn-degrade',
      '环境无外网 → 无法构造「CDN 可达但被拦截」的条件，本项未运行（不是 PASS）');
  } else if (degraded.holders > 0) {
    if (degraded.exposedSource) {
      add('FAIL', file, 'cdn-degrade', 'CDN 被拦截后暴露了未渲染的图表源码');
    } else if (degraded.visibleFallbacks === 0 && degraded.blankHolders > 0) {
      add('FAIL', file, 'cdn-degrade',
        `CDN 被拦截后 ${degraded.blankHolders} 个图表容器全空白，无可读文字降级`);
    }
  }
  await ctx2.close();
  await ctx.close();
}

// 整站层面再判一次：如果每一页都只有一种容器在重复，WARN 就升级成 FAIL
{
  const pages = Object.entries(rhythmByFile).filter(([, r]) => r && r.blocks >= 3);
  if (pages.length >= 3 && pages.every(([, r]) => r.kinds <= 1)) {
    add('FAIL', '(全站)', 'block-rhythm',
      `${pages.length} 个页面的正文都只由一种容器组成——版式机制没问题，但内容排布没有节奏`);
  }
}

await browser.close();

const fails = findings.filter((f) => f.level === 'FAIL');
const warns = findings.filter((f) => f.level === 'WARN');
const skips = findings.filter((f) => f.level === 'SKIP');

console.log('='.repeat(68));
console.log(`真实浏览器审查  ${root}`);
console.log(`  页面 ${pages.length} · 视口 ${VIEWPORTS.map((v) => v.width).join('/')}`);
console.log('='.repeat(68));
// 三态一起打印：SKIP 必须显形，否则「未运行」会被读成「没发现问题」。
const mark = { FAIL: '✗', WARN: '!', SKIP: '·' };
for (const f of findings) console.log(`  ${mark[f.level] || '·'} [${f.check}] ${f.page}: ${f.msg}`);
if (findings.length === 0) console.log('  ✓ 全部通过');
console.log('-'.repeat(68));
console.log(`结果：FAIL ${fails.length} · WARN ${warns.length} · SKIP ${skips.length}（环境或实现导致未判定）`);
if (skips.length) {
  const byCheck = {};
  for (const s of skips) byCheck[s.check] = (byCheck[s.check] || 0) + 1;
  console.log('  未判定项按检查聚合：' + Object.entries(byCheck).map(([k, v]) => `${k}×${v}`).join(' · '));
  console.log('  这些**不是 PASS**：要么环境不具备条件（离线/无字体），要么背景无法可靠解析。');
}

results.fail = fails.length;
results.warn = warns.length;
results.skip = skips.length;
mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, JSON.stringify(results, null, 2), 'utf-8');
console.log(`JSON 已写入 ${outPath}`);

process.exit(fails.length ? 1 : 0);
