# 前端工程：页面骨架、共享脚本、可访问性与图表

> SKILL.md 的「Phase 3 骨架」「Phase 4 视觉与交互」「Phase 5 验证」引用本文件。
> 核心命题：**视觉验收通过 ≠ 无障碍验收通过**，这是两件独立的事，必须分别检查。
>
> 目录：1 目录自足与页面骨架契约 · 2 共享脚本契约 · 3 键盘可达性 · 4 ARIA 状态 · 5 脚本顺序与死代码 · 6 宽图策略 · 7 图表降级 · 8 溢出根因 · 9 颜色对比度 · 10 与部署注入元素共处（右下角保留区） · 11 症状速查表

---

## 1. 目录自足与页面骨架契约

自足要求：`index.html` + 内容页 + `_shared/style.css` + `_shared/script.js`，全部相对路径，可离线打开基本内容。

```html
<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>页面标题 · 手册名</title>
<link rel="stylesheet" href="_shared/style.css">
<script defer src="_shared/script.js"></script>
</head>
<body>
<a class="skip-link" href="#main">跳到主内容</a>

<header class="site-head"><!-- 站名/作品名，非导航 --></header>
<nav class="site-nav" aria-label="手册主导航"><!-- 全站翻页 --></nav>

<main id="main" tabindex="-1">
  <h1>页面标题</h1>
  <p class="spoiler-note" role="note">本页覆盖第 1-3 卷。</p>
  <section id="sec-1" aria-labelledby="sec-1-title">
    <h2 id="sec-1-title">章节标题</h2>
    <!-- 知识单元：<article id="m-014" tabindex="0" aria-labelledby="m-014-title"> -->
  </section>
</main>

<footer class="site-foot"><!-- 数据截止、译名规则 --></footer>
</body>
</html>
```

带目录页要满足三件**契约**（写法自选）：`main` 只有一个、目录是带 `aria-label` 的 `<nav>`、宽内容不会把页面撑出横向滚动。骨架用 `.layout { grid-template-columns: var(--nav-w) minmax(0, 1fr) }` + `<nav class="toc" data-toc>` 演示其中一种，**那只是五分之一格**：契约之外还有两个轴由你选，骨架把它们做成了属性开关——`body[data-nav="left|right|top|inline"]` 决定目录落在哪，`body[data-outline="sticky|static|scroll|details|drawer"]` 决定它怎么工作，改两个属性就换一个视图，不用重写结构。

留这两个开关的理由是实测的：8 本（7 本已上线 + 骨架）里 4 本的宽屏目录都在左栏、3 本都是「sticky 侧轨 + 目录与大纲共用一栏」，而 `details` 折叠与 `scroll` 内部滚动两种工作方式 0 本用过——缺的不是禁令，是能跑的替代路径。骨架只实现一格，大家就都长那一格——`04` 第 3 节拒掉「骨架给一套好看默认视觉」是同一条道理的另一半。

**机制统一、参数各异，但视图的选择必须各异**（`check_layout_similarity.mjs` 在渲染后比三轴，不比参数）：

| 统一的是机制 | 各异的是参数 |
|---|---|
| 一行里几个卡片 → `repeat(auto-fit, minmax(N, 1fr))` 由浏览器算 | `N` 取本作最窄可读卡片的实测宽度（别取整成 `13rem` 就完事，取整最容易和别本撞同一个数） |
| 禁止 `repeat(3, 1fr)` 再在 `@media` 里逐档改列数 | 断点集合与「每一档改变什么」必须成表声明，值由本作卡片宽与导航宽推导 |
| 响应式 Grid 轨道一律 `minmax(0, …)`（裸 `1fr` 有隐式 `min-width:auto`，会被宽内容撑破） | 导航方位 / 宽度 / 折叠方式、正文列数与测量宽度、顶层 DOM 形状 |
| 目录与 `main` 的 DOM 先后顺序决定 Tab 顺序，改视觉位置用 CSS 而不是重排 DOM | 类名与自定义属性带本作前缀（`.pl-rail`、`.cell-hero`），不用 `.card` / `.layout` 这类无主通名 |

骨架硬规则：

| # | 规则 | 原因 | 脚本 |
|---|---|---|---|
| 1 | 每页恰好一个 `<main id="main" tabindex="-1">` | 屏幕阅读器地标导航；`tabindex="-1"` 让 skip link 与锚点焦点能落进来 | `check_structure.py` |
| 2 | 每页首个可聚焦元素是指向 `#main` 的 skip link | 键盘用户跳过大量前导导航的标准方案 | `check_structure.py` |
| 3 | 恰好一个 `h1`，标题层级不跳级 | 屏幕阅读器靠标题层级浏览结构 | `check_structure.py` |
| 4 | 多个 `<nav>` 等同角色地标各有**互不相同**的 `aria-label` | 否则地标列表里是两个无法区分的同名项 | `check_structure.py` |
| 5 | `<html lang="zh-Hans">` | 朗读引擎选音、断词 | `check_structure.py` |
| 6 | 所有内部链接相对路径 | 目录自足、可离线 | `check_links.py` |
| 7 | 每个 section 有稳定 id，每个知识单元有 `id="<前缀>-<三位>"` | 跨页引用与覆盖率统计的前提 | `check_index_coverage.py` |

关于第 2 条的一个重要判断：**已经有 skip link 就不要再去调整「侧栏目录 vs 正文」的 DOM 顺序**。Tab 顺序只看 DOM 源码顺序，完全不受 `grid-column` / `order` / `float` 等 CSS 视觉属性影响；反过来只改 CSS `order` 也不会改变 Tab 顺序——这是两套独立系统。为「少按几次 Tab」去重排 DOM，既要额外补 CSS 定位，又会打乱「先看目录再跳转」这类用户的心智模型。两种诉求用两种手段分别满足。

---

## 2. 共享脚本契约（`_shared/script.js`）

原则：**自动发现、幂等绑定、初始化适应真实 `defer`/内联/CDN 顺序。**

```js
/* 引入方式：<script defer src="_shared/script.js"></script> */
function bindAll(root = document) {
  bindFilters(root);        // 原生 button + aria-pressed
  bindToc(root);            // 目录高亮，用文档坐标
  bindAnchorFocus(root);    // 锚点跳转后焦点跟随
  bindDisclosure(root);     // 折叠：hidden/inert 同步
  bindScrollRegions(root);  // 横向滚动容器补齐键盘语义
  renderCharts(root);       // 统一注册图表容器 + 降级
}
window.handbook = { bindAll, registerChart };
```

强制点：

- 第三方库版本全站一致，且**锁到小版本**（`echarts@5.6.0`，不是 `echarts@5`）。
- 同一段配置/初始化代码一旦出现在第二个页面，立刻抽到 `_shared/script.js`——不要等它散落到五六个页面才想起重构。
- 页面里只保留**数据与一次注册调用**，不复制逻辑。
- 每个交互功能与它依赖的 HTML 结构一起提交；图表容器统一带同一标记 class（通用 resize 逻辑靠选择器找实例，漏加就**静默脱离**）。

---

## 3. 键盘可达性

### 3.1 视觉隐藏必须与键盘可达性同步

| 隐藏写法 | 移出 Tab 顺序？ | 后果 |
|---|---|---|
| `max-height:0; overflow:hidden` | ❌ 否 | 键盘用户在屏幕外「盲扫」大量隐藏链接，以为 Tab 键失灵 |
| `opacity: 0` | ❌ 否 | 聚焦到肉眼完全看不见的元素上（CSS 规范既有行为，不是 bug） |
| `visibility: hidden` | ✅ 是 | `.focus()` 会静默失效 |
| `display: none` / `hidden` 属性 | ✅ 是 | 完全移出可访问性树 |
| `inert` 属性 | ✅ 是 | **推荐**：浏览器自动把子树移出 Tab 顺序与可访问性树 |

```js
function collapse(panel, trigger) {
  // 边界情况：焦点正停在即将隐藏的子树内 → 必须先移交焦点，
  // 否则设 inert 的瞬间浏览器把焦点静默丢给 <body>，用户完全找不到光标
  if (panel.contains(document.activeElement)) trigger.focus();
  panel.inert = true;
  panel.hidden = true;
}
```

淡出动画配合 `visibility` 时，用 `transition-delay` 让 `visibility` 在淡出播完后才生效，避免打断视觉效果。

### 3.2 横向滚动容器必须键盘可达

宽图配了横向滚动容器后，若容器本身不可聚焦，键盘用户完全无法查看被截断在视口外的内容——只有鼠标/触屏用户能看到完整图表。

```html
<div class="scroll-x" tabindex="0" role="region" aria-label="产业链关系图（可横向滚动）">
  <div class="chart-wide" style="min-width:1120px">…</div>
</div>
```

浏览器对「可聚焦的可滚动容器」有原生方向键滚动支持，**不需要额外写 JS 事件监听**。

### 3.3 把展示区块改造成控件时补齐完整语义

只绑 `click` 事件、视觉上像按钮，实际缺三样：

1. `role="button"` + `tabindex="0"`——否则 Tab 不到；
2. 键盘事件（Enter / Space 触发同一逻辑；`role="button"` 还必须**手动阻止 Space 的默认页面滚动**）；
3. 状态的 ARIA 属性（见第 4 节）——只切 CSS class，屏幕阅读器完全无法感知状态。

对照 WAI-ARIA APG 对应控件（button / toggle / tab）的完整键盘交互再落地。**能用原生 `<button>` 就用原生 `<button>`**，这三样它全都自带。

### 3.4 锚点跳转后焦点跟随

点击目录锚点后页面滚到位，但焦点仍停在目录链接上——键盘用户再按 Tab 会跳到目录的下一个链接，与眼前内容毫无关系。

```js
if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
target.focus({ preventScroll: true });
```

这是 WAI-ARIA APG「锚点跳转后管理焦点」的标准做法。

### 3.5 知识单元的焦点停靠点

Tab 默认只到交互元素。章节、卡片、知识单元需要逐块阅读时显式给停靠点：

```html
<article id="m-014" class="unit" tabindex="0" aria-labelledby="m-014-title">
  <h3 id="m-014-title">M-014 用石灰岩烧制生石灰</h3>
</article>
```

密度权衡：单元超过约 40 个时，先只给章节级停靠点，卡片级由用户决定是否开启——Tab 过密同样是可用性问题。

### 3.6 目录高亮用文档坐标

```js
const top = el.getBoundingClientRect().top + window.scrollY;  // ✅ 文档坐标，嵌套滚动容器里依然准确
// el.offsetTop                                                                     // ❌ 相对 offsetParent，嵌套定位容器里会失真
```

或改用带有序目标的 `IntersectionObserver`。

### 3.7 常驻顶栏下的跳转偏移与回跳偏移

`position:sticky|fixed` 且贴着视口上沿的顶栏，会把两类落点压在它下面：点目录跳转的目标（含 `:target`），以及 Tab / Shift+Tab 造成的**焦点滚动**落点。浏览器对齐的是视口上沿——它不知道那儿有条顶栏。键盘用户看到的现象是「按了没反应」，因为焦点框正落在顶栏背后。

```css
/* 机制统一：只由 html { scroll-padding-top } 单点管住跳转 + 焦点两条路 */
:root { --topbar-h: 0px; }                                        /* 顶栏不吸顶留 0；吸顶填「实测总高 + 呼吸余量」（如 calc(64px + 12px)） */
html { scroll-padding-top: var(--topbar-h, 0px); }

/* ❌ 严禁在目标上再重复加 --topbar-h：
   按 CSS Scroll Snap 规范，scroll-padding-top 与 scroll-margin-top 是「相加」而非取 max()，
   两处各写一份顶栏高会让锚点落点双倍偏下、在顶栏下方露出大片上一节无关内容！
   main [id] { scroll-margin-top: calc(var(--topbar-h) + var(--step)); }  ← 错误：64 + 72 = 136px
   若个别目标确需额外多喘一口气，scroll-margin-top 只写增量（如 var(--step) / 8px）。 */
```

`scroll-padding-*` 属于**滚动容器**，锚点跳转与焦点滚动都吃它；`scroll-margin-*` 属于**被滚进视野的那一个元素自己**，且**与 `scroll-padding-*` 数值相加**。两者不等价：

| 写在哪 | 点目录跳转 | Shift+Tab 回跳 |
|---|---|---|
| 什么都不写 | 目标顶边贴 y=0，被压一个顶栏高 | 焦点元素整块落在顶栏底下 |
| 只写目标上的 `scroll-margin-top` | 修好（顶边 = 顶栏下沿） | **没修好**——获得焦点的是里面的 `button` / `a`，祖先上的偏移不算 |
| **只写 `html { scroll-padding-top }`（骨架默认推荐）** | **修好**（含呼吸余量，单一真源） | **修好** |
| 两处都写整份顶栏高（`topbar-double-offset`） | **双倍偏下**（露出上方无关内容） | 正常（`scroll-padding-top` 单份） |
| `html` 写顶栏高 + 个别目标写小增量 `var(--step)` | 修好，该目标多留一点呼吸位 | 修好 |

实测口径见 `04` §4（以及全站 8 本手册修复记录）。

三个容易失配的地方：

1. **顶栏高度是变量，且可能多层堆叠。**窄屏换行、标题折行都会改它的高度：在断点里给 `--topbar-h` 另写一档，或由 JS 在启动与 `resize` 时实测回写 CSS 变量。存在**多层垂直堆叠吸顶条**（如顶栏 + 筛选栏、窄屏顶栏 + 目录停靠条）时，填它们的**累加总高**；顶栏不吸顶或随滚动收起的那一档要把偏移归零。
2. **JS 自己滚，就得自己减。**§3.4 的 `focus({ preventScroll: true })` 把滚动权交回给你，此时 CSS 那两个属性帮不上手：

```js
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const bar = document.querySelector('.site-head');
const pos = bar ? getComputedStyle(bar).position : '';
const barH = pos === 'sticky' || pos === 'fixed' ? bar.offsetHeight : 0;   // 顶栏不吸顶 → 0（多层吸顶需累加）
const root = getComputedStyle(document.documentElement);
const gap = parseFloat(root.getPropertyValue('--step')) || 0;              // 就是 CSS 里那点上呼吸位
window.scrollTo({ top: Math.max(0, el.getBoundingClientRect().top + window.scrollY - barH - gap), behavior: reduce ? 'auto' : 'smooth' });
```
   注意 `barH` 读的是**渲染后的 `offsetHeight`**（顶栏换行时自动跟着变），不是 CSS 里写死的那个数；`gap` 直接取 `--step`，不要再引入第二个常量。

   CSS 与 JS 必须读同一个数（都从 `--topbar-h` 起），两处各写一份字面量迟早对不上；对不上的时候比没做更难查——跳转与回跳会给出两种不同的落点。
3. **交付前必须实操点击 + 截图视觉确认，不得凭 CSS 纯猜。** 在宽屏（如 `1440×900`）与窄屏（如 `360×780`）下真实点击目录/大纲锚点（可配合 `browser_audit.mjs --shot-jumps <dir>` 导出跳转截图），肉眼确认目标标题/卡片顶边紧贴吸顶栏下沿留出舒适呼吸位（既无遮挡，也未多空出大片前文）。

底线：**WCAG 2.2 SC 2.4.11「Focus Not Obscured (Minimum)」（AA）**——焦点元素不得被作者内容**整块**遮住；只遮一部分在 AA 放过，AAA 的 SC 2.4.12 才要求完全可见。`browser_audit.mjs` 就按这个分档：整块被遮报「缺陷」口径、部分被遮报「警告」口径，两者都记 WARN 不阻断（历史手册不能因为新检查变红）。

---

## 4. ARIA 状态

视觉高亮存在、ARIA 状态缺失，是最容易被自查误判为「不存在」的问题——用鼠标和眼睛验收时体验完全正常。必须去读**可访问性树**才能发现（无头浏览器读 `Accessibility.getPartialAXTree` 的 `properties`，而不是看 DOM class）。

| 场景 | 正确属性 | 说明 |
|---|---|---|
| 可切换的筛选 / 开关按钮 | `aria-pressed="true\|false"` | 未激活写 `false`，**不是删掉属性** |
| 导航中标记「当前所在整个页面」 | `aria-current="page"` | 规范定义的专属枚举值 |
| 跟随滚动标记「当前所在页内区块」 | `aria-current="true"` | 与上一条语义不同，不要混用 |
| 标签页 | `role="tablist"` + `aria-selected` + `aria-controls` | 配合 roving tabindex |
| 动态更新区域（筛选结果计数） | `aria-live="polite"` | 数量变化时播报 |
| 折叠面板 | `aria-expanded` + `aria-controls` + 面板 `hidden`/`inert` | 三者同步，缺一即误报 |
| 抽屉式目录（`body[data-outline="drawer"]`） | 额外的三条约定：`Esc` 关闭、点抽屉内锚点后自动关闭、关闭后焦点留在触发按钮 | 抽屉浮在正文之上，用户没有「点外面」这个落点，`Esc` 是唯一退路；焦点不归还就等于把人困在页面顶部 |

折叠与抽屉的**初始状态由脚本建立，不写进标记**：`<body>` 上的 `data-nav` / `data-outline` 只声明选了哪一格，
`hidden` / `inert` 与触发按钮的可见性都由 `bindDisclosure` 在绑定时设。理由很实际——把状态写进标记，脚本没跑起来时
目录就永久消失（无 JS 用户读不到），而 CSS 又没法可靠地把它「解禁」（`inert` 不能由 CSS 撤销）。骨架里
`.toc[data-bound]` 这个门就是为这件事留的：CSS 只对「已被脚本接管」的目录施加抽屉几何。

样式跟着状态属性走（`.filter[aria-pressed="true"]{…}`），不另设一个只有视觉的 class——两套真源迟早会不同步。

**技术论断要查证权威规范原文**（W3C WAI-ARIA、MDN）再写，不要凭记忆断言某属性支持/不支持某取值。凭印象写错的技术说明会一直留在文档里误导后来者。

---

## 5. 脚本顺序与死代码防治

页面专属功能不要依赖「内联脚本一定晚于共享脚本执行」这个假设。真实页面里 `defer`、内联脚本、CDN 三者的执行顺序必须实测。

推荐模式——共享脚本自动发现 + 幂等绑定：

```js
root.querySelectorAll('[data-filter]:not([data-bound])').forEach(el => {
  el.dataset.bound = '1';
  /* … */
});
```

死代码三类，都不会报错，只能主动查：

| 症状 | 为什么会发生 | 怎么防 |
|---|---|---|
| JS 里有筛选函数，HTML 里从没放触发元素 | 脚本「找不到元素就 return」，静默无报错 | 每写完一个交互，在真实浏览器点一次确认生效 |
| `data-*` 值与可见文案不一致 | 数据与模板分两次写 | 功能与它依赖的 HTML 结构一起提交 |
| 样式表里 0 次出现的 class 选择器 | 改版后遗留 | 核对每个 class 在全部页面的实际出现次数再清理（先排查是否 JS 动态插入） |

---

## 6. 宽图策略

**判断图表是否成功，看文字是否可读，不是看它是否勉强塞进容器。**

图表库默认的「自适应容器宽度」本意是防溢出，代价是牺牲可读性。对时间线、关系图、多分支流程图这类天然需要宽画布的类型，压缩是**错误的默认行为**——这是「默认值合理性」的典型例子，不要照搬默认。

```text
宽图 = 保留真实尺度 + 外层容器横向滚动 + 容器可聚焦
```

```js
mermaid.initialize({
  startOnLoad: false,
  securityLevel: 'strict',
  // Mermaid 12+ 默认切换为 elk / neo / minNodeWidth: 120 / wrappingWidth: 120；
  // 显式锁定 dagre / classic 与传统节点宽度，避免流程图箭头突然出现直角折线与短标签被拉宽
  layout: 'dagre',
  look: 'classic',
  flowchart: { useMaxWidth: false, minNodeWidth: 0, wrappingWidth: 200 },
});
```

```css
.chart-wide > svg { flex: 0 0 auto; max-width: none; }
```

密集标签处理（时间线 / 散点 / 关系图至少采用一种）：算出「全部标签互不重叠所需的**绝对最小宽度**」并直接设定、标签抽稀、隐藏重叠、tooltip、文字版。**用响应式百分比宽度硬凑几乎必然在窄屏失败**——这是信息密度与百分比宽度之间的结构性矛盾，不会随视口放宽自动消失。

---

## 7. CDN 单点按需加载与图表降级

### 7.1 CDN 单源与单点加载约定（方案 B）

| 资源类型 | 允许的 CDN 源 | 唯一允许的声明位置 | 禁止写法 |
|---|---|---|---|
| **字体 / CSS** | `fonts.googleapis.com`（带 `&display=swap`） | `_shared/style.css` 顶部单条 `@import url(...)` | 在各 HTML 页面重复写 `<link rel="stylesheet">` / `<link rel="preconnect">` 或内联 `@import` |
| **JS 库（npm）** | 主源 `cdn.jsdelivr.net`，可选**同构镜像** `fastly.jsdelivr.net` 同版本同路径兜底 | `_shared/script.js` 顶部 `CDN_LIBS` 常量表，按 DOM/队列**按需动态加载** | 在 HTML 页面写外部 `<script src="https://...">` 或内联 `import ... from 'https://...'`；使用 `staticfile.org`、`unpkg.com` 等扁平目录或异构源 |

补充约定：
- **版本锁三位**：所有 npm 库 URL 必须锁到 `@x.y.z`（如 `echarts@6.1.0`、`mermaid@12.4.1`），禁止 `@6` / `@5.6` / `@latest`（`check_structure.py` 的 `cdn-pin` 记 FAIL，同时扫描 HTML 与 JS `import()`）。
- **Mermaid 统一 ESM**：使用 `dist/mermaid.esm.min.mjs`，由 `_shared/script.js` 检测到 `.mermaid` 节点时再动态 `import()`；分册若需差异化 `themeVariables`，从 `<body data-series="...">` 或 CSS 变量读取，不在每个 HTML 里复制整段 `import`。
- **ECharts 走回调注册**：页面内联脚本不直接裸调 `echarts.init()`，改用 `(window.__handbookQueue = window.__handbookQueue || []).push(function (hb) { ... })` 配合 `hb.ensureECharts().then(...)`，彻底规避 `defer` / 内联 / CDN 时序竞态。
- 浏览器无法通过 CSS 加载 JS，因此「两类单点」是最低冗余的标准结构；静态检查由 `check_structure.py` 的 `cdn-pin` / `cdn-source` / `cdn-scattered` 守门。

### 7.2 图表降级（两种失败模式）

CDN 失败有**两种**模式，只覆盖一种等于没做降级：

| 失败模式 | 表现 | 兜底 |
|---|---|---|
| 明确报错（404 / DNS 失败） | `onerror` 触发 | `.catch()` 捕获 |
| 长时间挂起不报错 | 一直 pending | `Promise.race` 加超时 Promise（6000ms 起） |

```js
const withTimeout = (p, ms = 6000) =>
  Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('chart-timeout')), ms))]);

withTimeout(loadChartLib()).then(render).catch(() => showFallback(container));
```

降级内容三条规则：

1. **复用图表下方本就存在的人工文字说明**，不要另写一份——避免图文不一致，也省工作量；
2. 降级后必须是可读的**文字或表格**，不能是空白，更不能把未渲染的图表源码（Mermaid 语法、ECharts 配置）直接暴露给用户；
3. 任何「承诺了降级行为」的文案，写完必须**真实触发一次该场景**验证：用浏览器自动化的网络拦截（CDP `Network.setBlockedURLs`）屏蔽 CDN 域名后重载，观察每个图表容器的表现，而不是读代码猜「应该会怎样」。

基础功能（正文、目录、搜索、Tab 导航）永远不得依赖图表库。

---

## 8. 页面级横向溢出的根因

CSS Grid 的 `fr` 单位规范上带 `min-width: auto`（轨道最小宽度 = 内容固有最小宽度）。很多人以为 `1fr` 是「占满剩余空间且不会被撑大」，实际不是——只有显式写 `minmax(0, 1fr)` 才把这个隐式最小值归零。

```css
.layout { grid-template-columns: 16rem 1fr; }                 /* ❌ 宽图撑开轨道，整页横向滚动 */
.layout { grid-template-columns: 16rem minmax(0, 1fr); }      /* ✅ */
.flex-item { min-width: 0; }                                   /* flex 同理 */
```

**这类问题常被「压缩型」图表方案掩盖**（图被压小了永远撑不大容器），改成「保留真实尺度」后才突然暴露。两类问题同源，一次性规划到位。

检测：多档视口（360 / 768 / 1024 / 1440）下核对 `document.documentElement.scrollWidth <= window.innerWidth`。

---

## 9. 颜色对比度

- 不能只测静止态。文字色在静止背景上达标，悬停后背景变化可能让对比度掉到不达标——这种状态只在瞬间存在、肉眼还勉强可辨，常规验收几乎必然漏掉。必须强制触发 `:hover` / `:focus` / `:active`（CDP `CSS.forcePseudoState`）后**实测渲染出的色值**再代入 WCAG 公式，不能只对静态 CSS 源码里的色值做理论计算。
- 改了标签语义就可能引入对比度问题：`td` 改成 `th` 会连带套上全局样式表里 `th` 的深色底规则。**任何 HTML 标签类型的调整，都要检查全局样式表里是否有按标签选择器（而非类选择器）生效的规则会被波及。**
- **共用色值的统一微调优于局部打补丁**：某变量在某处失配时，优先调整该变量本身（保持色相、只调亮度）使其在全部场景达标，再复核观感；给那一处单独换色会制造视觉例外并抬高长期维护成本。
- 语义不能只靠色相区分，标签本身要带文字（色觉障碍与灰度打印都能读）。
- 目标线：正文 ≥ 7:1（AAA），辅助文字 ≥ 4.5:1；做了深浅双模式就两套都测。

---

## 10. 与部署注入元素共处：右下角保留区

站点部署时 CI 会向手册的每个页面（**除手册自己的 `index.html`**）注入一个「返回项目主页」的悬浮按钮，样式与脚本来自站点仓库的 `_shared/home-button.{css,js}`：

数值**不在本文抄写**，唯一真源是站点仓库 `_shared/home-button.css` 顶部的 `:root { --reserved-* }`，
`check_float_zone.py` 直接解析那份 CSS（解析不到就记 SKIP，绝不回退到内置数字）。
为什么连「48×48」这行也不留：抄一份就等于多一处会过期的常量——曾经 9 个文件各有一份，
改一处漏八处，而自检只核对文档之间是否一致，核对不到「文档 vs CSS」。

| 视口 | 选择器 | 定位 | 距底 | 距右 | 尺寸 | z-index | `:hover` |
|---|---|---|---|---|---|---|---|
| 桌面（默认） | `#home-button` | `position:fixed` | `--reserved-bottom` | `--reserved-right` | `--reserved-size` | 90 | `scale(--reserved-hover-scale)` |
| 窄屏 `max-width:768px` | `#home-button` | 同上 | `--reserved-bottom-mobile` | `--reserved-right-mobile` | `--reserved-size-mobile` | 90 | 同上 |

**保留区** = 按钮本体矩形（`距底 … 距底+尺寸` × `距右 … 距右+尺寸`），另加
`--reserved-gap-above` / `--reserved-gap-below` 两个最小间隙。
它由站点仓库写死，**手册作者没写它、本地打开也看不到它**，线上却一定在——
这类冲突属于「本地不可见」，只能靠约定加静态检查提前抓。

三条合法摆法：

| 想要的效果 | 怎么写 | 为什么合法 |
|---|---|---|
| 与主页按钮**同列堆叠**（推荐：回顶在它正上方） | `right: 1.5rem; bottom: calc(5.5rem + 48px + 12px)` | 同列、间隔 12px ≥ 10px，视线只需扫竖排一角 |
| 回顶放在主页按钮**下方** | `right: 1.5rem; bottom: 1.25rem`，尺寸 ≤ 40px，`:hover` 只变色 | 顶边 ≈ 52px < 保留区下缘 88px，间隙 36px |
| 彻底避开 | 悬浮元素锚 `left`，或 `bottom ≥ 10rem` | 水平或竖直都不相交 |

四个易踩的坑：

1. **窄屏要单独算。**注入按钮的窄屏档是 `max-width:768px`。一个 `bottom:1.5rem` + 56px 的自建按钮在桌面只是 8px 擦边，到 ≤767px 就是实打实的 8px 重叠——两个断点都得判。
2. **`:hover` 的 `scale` / `translateY` 会吃掉间隙。**静止态留 8px、悬停放大 1.1× 就伸进保留区了。回顶按钮的悬停最好只改颜色或边框。
3. **用 `calc()` 引变量，别抄第二份数字。**把 `--home-reserve: 5.5rem`、`--home-size: 48px` 写进自己的 `:root`，位置一律 `calc()` 出来：注入按钮改了数值时只有变量化的写法还有救；`check_float_zone.py` 也会折算这种 `calc(var(…))`（折不出来记「未判定」，不会假装通过）。
4. **出现时别做淡入。**`.is-visible` 用 `transition: none`，只给消失留淡出：淡入会在上百毫秒里留下 `opacity≈0` 的中间态，键盘用户和自动化验收都可能在那一刻取到「看不见但可聚焦」的假状态。

---

## 11. 症状速查表

| 症状 | 一线修复 | 仍失败兜底 |
|---|---|---|
| Tab 扫到看不见的元素 | 隐藏时加 `inert` 或 `visibility:hidden` | 改 `hidden` 属性 |
| Tab 跳过核心内容 | 章节 / 卡片加 `tabindex="0"` + `role` | 降级为只给章节级停靠点 |
| 焦点跳转后不知在哪 | 目标加 `tabindex="-1"` 后 `.focus()` | 加可见的「已跳转到 X」提示 |
| 目录高亮错位 | `getBoundingClientRect().top + scrollY` | 有序目标 `IntersectionObserver` |
| 图表窄屏不可读 | `min-width` + 外层 `.scroll-x` | 改表格 / 纯文字 |
| 整页横向滚动条 | `minmax(0,1fr)` + `min-width:0` | 简化宽内容布局 |
| 卡片在某档宽度挤成两行半 / 突然只剩一张 | 列数交给 `auto-fit + minmax(N,1fr)` 算，别用 `repeat(3,1fr)` 手调 | 该档单独写一条 `grid-template-columns`，并把这条断点记进断点表 |
| 新手册和已有那本「说不上哪样但就是很像」 | 别调配色、别改类名——换**目录方位**、换**大纲形态**（文内 / `details` 折叠 / 抽屉）、换首页首屏的排布；跑 `check_layout_similarity.mjs` 看三轴里哪几轴判同 | 只撞一轴（例如都在左栏）可以接受：在交付说明里写明与哪本比过、为什么这一格值得共用 |
| CDN 挂了只剩空白或源码 | `.catch()` + 超时兜底显示文字版 | 图表整体改静态 SVG |
| 屏幕阅读器读不出状态 | 补 `aria-pressed` / `aria-current` | 加视觉隐藏的状态文字 |
| 悬停态对比度不足 | 调共用变量亮度 | 悬停改用下划线 / 边框而非变色 |
| 内联脚本先于依赖执行 | 共享脚本自动发现 + 幂等绑定 | 页面脚本移到依赖之后 |
| 交互写了没生效也不报错 | 查 HTML 里是否真有触发元素与 `data-*` | 删掉未接入的功能，不留死代码 |
| 上线后右下角两个悬浮按钮叠在一起 | 按 §10 的保留区重排（同列堆叠留 ≥10px） | 挪到左下角，或去掉自建的回顶按钮 |
| 按 Shift+Tab 看不到焦点框、点目录像跳错了位置 | 常驻顶栏没留偏移：`html { scroll-padding-top: var(--topbar-h) }`（§3.7） | 自写滚动逻辑时改读实测顶栏高，CSS 与 JS 用同一个数 |
