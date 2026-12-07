// ============================================================
// 《来自新世界》知识点手册 — 共享交互脚本
// 职责：
//   1. 依据 nav-data.js 动态渲染顶部导航（含响应式"更多"收纳与移动端抽屉）
//   2. 自动扫描当前页标题，生成页内大纲目录（无需每页手写）
//   3. 统一初始化 Mermaid（若页面存在图表）
//   4. 滚动分组浮现动画、返回顶部按钮
// ============================================================

(function () {
  "use strict";

  // ============================================================
  // 0a. CDN 单点按需加载（方案 B：主源 jsdelivr + 同构镜像 fastly 兜底）
  // ============================================================
  var CDN_LIBS = {
    echarts: [
      "https://cdn.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js",
      "https://fastly.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js"
    ],
    mermaid: [
      "https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs",
      "https://fastly.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs"
    ]
  };
  var libPromises = Object.create(null);

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise(function (_, reject) {
        setTimeout(function () { reject(new Error("cdn-timeout")); }, ms || 4500);
      })
    ]);
  }

  function loadScript(key, urls, globalName, ms) {
    if (globalName && window[globalName]) return Promise.resolve(window[globalName]);
    if (libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function (chain, url) {
      return chain.catch(function () {
        return withTimeout(new Promise(function (resolve, reject) {
          var s = document.createElement("script");
          s.src = url;
          s.async = true;
          s.onload = function () {
            if (!globalName || window[globalName]) resolve(globalName ? window[globalName] : true);
            else reject(new Error(key + "-missing-global"));
          };
          s.onerror = function () { reject(new Error(key + "-load-error")); };
          document.head.appendChild(s);
        }), ms || 4500);
      });
    }, Promise.reject(new Error("init")));
    return libPromises[key];
  }

  function loadEsm(key, urls, ms) {
    if (libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function (chain, url) {
      return chain.catch(function () {
        return withTimeout(import(url), ms || 4500);
      });
    }, Promise.reject(new Error("init")));
    return libPromises[key];
  }

  function showChartFallback(el, defaultMsg) {
    if (!el || el.dataset.fallbackShown) return;
    el.dataset.fallbackShown = "1";
    el.hidden = true;
    var frame = el.closest ? el.closest(".chart-frame") : el.parentNode;
    if (!frame || frame.querySelector(".chart-offline-note")) return;
    var sr = frame.querySelector(".sr-only");
    var note = document.createElement("p");
    note.className = "chart-offline-note";
    note.style.cssText = "margin:.5rem 0 0;font-size:.88rem;line-height:1.7;color:var(--ink-muted,#5a5a52);";
    note.textContent = sr ? ("〔离线/CDN 未就绪，已显示文字说明〕" + sr.textContent.replace(/\s+/g, " ").trim()) : defaultMsg;
    frame.appendChild(note);
  }

  function flushEChartsQueue() {
    var q = window.__ssyChartQueue;
    if (!Array.isArray(q) || !q.length) return;
    var tasks = q.splice(0, q.length);
    loadScript("echarts", CDN_LIBS.echarts, "echarts", 4500)
      .then(function (echarts) {
        tasks.forEach(function (fn) {
          if (typeof fn === "function") {
            try { fn(echarts); } catch (e) {}
          }
        });
      })
      .catch(function () {
        document.querySelectorAll(".chart-canvas").forEach(function (el) {
          if (!el.firstChild) showChartFallback(el, "〔统计图需联网加载 ECharts 后渲染〕");
        });
      });
  }
  window.__ssyRunCharts = function () {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", flushEChartsQueue, { once: true });
    } else {
      flushEChartsQueue();
    }
  };

  // ============================================================
  // 0. 全站导航单一数据源
  // 修改本段即可同步更新所有页面的顶部导航，无需逐页手写
  //
  // 结构说明：
  //   chapters — 正传六部，桌面端收纳进"正卷"下拉菜单，
  //              移动端与前传合并为一组网格
  //   prequel  — 前传，独立入口
  //   others   — 辅助页面（人物图鉴 / 术语全解 / 改编对照 / 参考文献）
  // ============================================================

  var SSY_NAV = {
    chapters: [
      { href: "part-01-young-leaves.html", num: "一", title: "若叶时节", desc: "神栖66町的社会结构、咒力初显、图书馆机器人揭示的禁忌历史。" },
      { href: "part-02-summer-dark.html", num: "二", title: "夏闇", desc: "化鼠巢穴遇险，真社会性生物社会与蜂类隐喻的初步展开。" },
      { href: "part-03-deep-autumn.html", num: "三", title: "深秋", desc: "业魔诞生与瞬之死，惊恐障碍与失控心理机制的文学转译。" },
      { href: "part-04-winter-thunder.html", num: "四", title: "冬之远雷", desc: "伦理委员会的社会筛选机制，逃亡叙事与化鼠势力格局变化。" },
      { href: "part-05-conflagration.html", num: "五", title: "劫火", desc: "化鼠全面叛乱，生物武器\"赛科巴斯特\"与攻击抑制的伦理极限。" },
      { href: "part-06-bonfire-in-darkness.html", num: "六", title: "暗夜燃烧的篝火", desc: "废墟东京的终局对决，化鼠真相大白与文明重建的哲学收束。" }
    ],
    prequel: { href: "prequel-zero-year.html", num: "前传", title: "新世界零年", desc: "咒力被科学证实的黎明期，社会失序与\"暗黑时代\"的开端。" },
    others: [
      { href: "characters.html", label: "人物图鉴", desc: "回顾一班六人与化鼠阵营的完整人物关系。" },
      { href: "worldbuilding-glossary.html", label: "术语全解", desc: "咒力体系、地理设定与化鼠社会分级速查。" },
      { href: "adaptations-compare.html", label: "改编对照", desc: "小说·漫画·动画三版本的还原度与差异解析。" },
      { href: "references.html", label: "参考文献", desc: "原作资料索引与十大学科延伸阅读方向。" }
    ]
  };

  // ============================================================
  // 0.5 全站共享内容片段（如页脚声明），避免每页重复手写
  // ============================================================

  var SSY_FOOTER_HTML =
    '<p>本手册为非官方整理，内容仅供学习与交流；《来自新世界》相关版权归贵志祐介、讲谈社及相关权利方所有。</p>';

  var CURRENT_FILE = (window.location.pathname.split("/").pop() || "index.html");

  // ============================================================
  // 0.6 背景滚动锁定（供移动端抽屉 / 页内大纲面板等浮层复用）
  // 用 position:fixed 锁住 <body> 而非仅设 overflow:hidden，
  // 是因为后者在 iOS Safari 上无法阻止触摸滑动穿透到背景内容；
  // 锁定前记录当前滚动位置，解锁时精确恢复，避免用户找不到
  // 打开浮层前所在的阅读位置。
  // ============================================================

  var scrollLockCount = 0;
  var scrollLockY = 0;

  // 瞬时（无动画）滚动到指定纵向位置。
  //
  // 为什么不能直接 window.scrollTo(0, y)：style.css 里给 <html> 设了
  // scroll-behavior: smooth，这会让所有"未显式指定 behavior"的程序化
  // 滚动（包括两参数形式的 scrollTo）都被浏览器当成平滑滚动来执行。
  // 而 unlockBodyScroll 解锁时的场景是：body 刚从 position:fixed 恢复
  // 成普通文档流，此刻文档的滚动位置是 0（页面视觉上瞬间回到了顶端），
  // 紧接着要把它"复原"到打开浮层前的位置——这一步必须是瞬时的，否则
  // 用户看到的就是"从页面顶端一路平滑滚回原位"，若此时还叠加了锚点
  // 跳转（点击大纲项），就变成"从顶端一路滚到目标"，而不是从当前
  // 阅读位置出发。
  //
  // 做法：临时用内联样式把 <html> 的 scroll-behavior 压成 auto，滚完
  // 立即还原。scrollTo 的 auto 行为是同步完成的，所以还原不会影响
  // 本次滚动；同时兼容所有浏览器（不依赖 behavior:"instant" 枚举值，
  // 旧版 Safari 传入未知枚举会直接抛 TypeError）。
  function scrollToInstant(y) {
    var root = document.documentElement;
    var prev = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    window.scrollTo(0, y);
    root.style.scrollBehavior = prev;
  }

  function lockBodyScroll() {
    if (scrollLockCount === 0) {
      scrollLockY = window.scrollY || window.pageYOffset || 0;
      document.body.style.position = "fixed";
      document.body.style.top = "-" + scrollLockY + "px";
      document.body.style.left = "0";
      document.body.style.right = "0";
      document.body.style.width = "100%";
    }
    scrollLockCount++;
  }

  function unlockBodyScroll() {
    if (scrollLockCount === 0) return;
    scrollLockCount--;
    if (scrollLockCount === 0) {
      document.body.style.position = "";
      document.body.style.top = "";
      document.body.style.left = "";
      document.body.style.right = "";
      document.body.style.width = "";
      // 必须瞬时复原，见 scrollToInstant 的说明。
      scrollToInstant(scrollLockY);
    }
  }

  // ============================================================
  // 0.7 焦点陷阱（供导航抽屉 / 页内大纲面板等模态浮层复用）
  //
  // 解决的问题：浮层打开后，键盘 Tab / Shift+Tab 不应该能移动到
  // 遮罩之下的背景内容——此前只做了遮罩视觉遮挡与点击关闭，纯键盘
  // 用户依然可以"看不见但能 Tab 到"背景里的链接/按钮，体验断裂。
  //
  // 实现分两层：
  //   1) 主方案——把背景内容（除浮层自身外的所有兄弟节点）设置
  //      inert 属性。inert 是浏览器原生支持的"冻结"机制，一次性
  //      同时解决键盘可达性、鼠标点击穿透、屏幕阅读器可读性三个
  //      问题，且无需自己维护复杂的选择器去查找"所有可聚焦元素"。
  //   2) 兼容兜底——即使运行环境不支持 inert（属性会被静默忽略），
  //      仍额外监听 Tab 键手动实现"焦点循环"：Tab 到容器内最后一个
  //      可聚焦元素时跳回第一个，Shift+Tab 同理反向跳转，确保旧版
  //      浏览器下键盘焦点也不会意外逃逸到浮层之外。
  //
  // 用法：
  //   var trap = createFocusTrap(containerEl);
  //   trap.activate();   // 打开浮层时调用
  //   trap.deactivate(); // 关闭浮层时调用
  // ============================================================

  var FOCUSABLE_SELECTOR =
    'a[href], button:not([disabled]), textarea:not([disabled]), ' +
    'input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function createFocusTrap(container, exclude) {
    // exclude：额外排除、不参与冻结的元素（如浮层自带的点击遮罩——
    // 它视觉上属于"背景"，但承担"点击空白处关闭浮层"的交互职责，
    // 若也被 inert 冻结会导致这个点击关闭功能失灵）。
    var excludeList = exclude || [];
    var inertedSiblings = [];
    var keydownHandler = null;

    function getFocusable() {
      return Array.prototype.slice
        .call(container.querySelectorAll(FOCUSABLE_SELECTOR))
        .filter(function (el) {
          return el.offsetParent !== null; // 排除被 display:none 隐藏的项
        });
    }

    function setInertOnBackground(on) {
      // 把 <body> 的直接子节点中，不属于当前浮层容器、也不在排除
      // 名单内的节点整体冻结。直接子节点通常是
      // <header>/<section class="hero">/<main>/<footer> 以及本脚本
      // 动态挂载的各类浮层（抽屉、遮罩等），逐一处理即可覆盖全站
      // 页面结构，不需要为每个页面单独适配。
      if (on) {
        inertedSiblings = [];
        Array.prototype.forEach.call(document.body.children, function (el) {
          if (el === container || el.contains(container) || container.contains(el)) return;
          if (excludeList.indexOf(el) !== -1) return;
          if ("inert" in el && !el.inert) {
            el.inert = true;
            inertedSiblings.push(el);
          }
        });
      } else {
        inertedSiblings.forEach(function (el) { el.inert = false; });
        inertedSiblings = [];
      }
    }

    function handleKeydown(e) {
      if (e.key !== "Tab") return;
      var focusable = getFocusable();
      if (!focusable.length) return;
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      // 焦点打开时被程序化地放在容器本身（container，带 tabindex="-1"，
      // 不属于 getFocusable() 的结果集），此时按 Shift+Tab 应视为
      // "从起点位置往前找"，同样需要跳到内部最后一个元素，否则会被
      // 浏览器原生行为带到容器之外。
      var atStart = document.activeElement === first || document.activeElement === container;
      if (e.shiftKey && atStart) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }

    return {
      activate: function () {
        setInertOnBackground(true);
        keydownHandler = handleKeydown;
        container.addEventListener("keydown", keydownHandler);
        // 把焦点移入浮层本身：容器上已有 aria-label/role，读屏软件
        // 会在此刻播报浮层名称，明确告知用户"已进入一个新的操作区域"。
        if (!container.hasAttribute("tabindex")) {
          container.setAttribute("tabindex", "-1");
        }
        container.focus({ preventScroll: true });
      },
      deactivate: function () {
        setInertOnBackground(false);
        if (keydownHandler) {
          container.removeEventListener("keydown", keydownHandler);
          keydownHandler = null;
        }
      }
    };
  }

  // ============================================================
  // 1. 顶部导航渲染
  // ============================================================

  function buildLink(href, label, extraClass) {
    var a = document.createElement("a");
    a.href = href;
    a.textContent = label;
    if (extraClass) a.className = extraClass;
    if (href === CURRENT_FILE) a.classList.add("active");
    return a;
  }

  function buildChapterLink(item, withNum) {
    var a = document.createElement("a");
    a.href = item.href;
    if (item.href === CURRENT_FILE) a.classList.add("active");
    if (withNum) {
      var num = document.createElement("span");
      num.className = "chap-num";
      num.textContent = item.num;
      var title = document.createElement("span");
      title.textContent = item.title;
      a.appendChild(num);
      a.appendChild(title);
    } else {
      a.textContent = item.num + " · " + item.title;
    }
    return a;
  }

  function initNav() {
    var nav = SSY_NAV;
    if (!nav || !nav.chapters) return;

    var navWrap = document.querySelector(".nav-wrap");
    if (!navWrap) return;

    var flatOthers = nav.others || [];

    // ============================================================
    // 桌面导航：正卷(六部)下拉 + 前传/辅助页平铺
    // ============================================================

    var primary = document.createElement("div");
    primary.className = "nav-primary";

    // ---- "正卷·六册"下拉 ----
    var chaptersWrap = document.createElement("div");
    chaptersWrap.className = "nav-chapters-wrap";
    var chaptersToggle = document.createElement("button");
    chaptersToggle.type = "button";
    chaptersToggle.className = "nav-chapters-toggle";
    chaptersToggle.setAttribute("aria-expanded", "false");
    var chaptersActive = nav.chapters.some(function (c) { return c.href === CURRENT_FILE; });
    if (chaptersActive) chaptersToggle.classList.add("active");
    chaptersToggle.innerHTML = '<span>正卷 · 六册</span><span class="chev"></span>';
    var chaptersMenu = document.createElement("div");
    chaptersMenu.className = "nav-chapters-menu";
    nav.chapters.forEach(function (item) {
      chaptersMenu.appendChild(buildChapterLink(item, true));
    });
    chaptersWrap.appendChild(chaptersToggle);
    chaptersWrap.appendChild(chaptersMenu);

    chaptersToggle.addEventListener("click", function (e) {
      e.stopPropagation();
      var isOpen = chaptersMenu.classList.toggle("open");
      chaptersToggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });
    document.addEventListener("click", function (e) {
      if (!chaptersWrap.contains(e.target)) {
        chaptersMenu.classList.remove("open");
        chaptersToggle.setAttribute("aria-expanded", "false");
      }
    });

    primary.appendChild(chaptersWrap);

    // ---- 前传 + 辅助页平铺 ----
    if (nav.prequel) {
      primary.appendChild(buildLink(nav.prequel.href, nav.prequel.num + " · " + nav.prequel.title));
    }
    flatOthers.forEach(function (item) {
      primary.appendChild(buildLink(item.href, item.label));
    });

    navWrap.appendChild(primary);

    // ============================================================
    // 移动端：汉堡按钮 + 抽屉（分组网格，自动换行两端对齐）
    // ============================================================

    var burger = document.createElement("button");
    burger.type = "button";
    burger.className = "nav-burger";
    burger.setAttribute("aria-label", "打开导航菜单");
    burger.setAttribute("aria-expanded", "false");
    burger.innerHTML = "<span></span><span></span><span></span>";
    navWrap.appendChild(burger);

    var drawerOverlay = document.createElement("div");
    drawerOverlay.className = "nav-drawer-overlay";

    var drawer = document.createElement("nav");
    drawer.className = "nav-drawer";
    drawer.setAttribute("aria-label", "移动端手册导航");

    var chaptersLabel = document.createElement("div");
    chaptersLabel.className = "nav-drawer-label";
    chaptersLabel.textContent = "正卷 · 六册 ＋ 前传";
    var chaptersGrid = document.createElement("div");
    chaptersGrid.className = "nav-drawer-grid chapters-grid";
    nav.chapters.forEach(function (item) {
      chaptersGrid.appendChild(buildChapterLink(item, true));
    });
    if (nav.prequel) {
      chaptersGrid.appendChild(buildChapterLink(nav.prequel, true));
    }

    var othersLabel = document.createElement("div");
    othersLabel.className = "nav-drawer-label";
    othersLabel.textContent = "辅助阅读";
    var othersGrid = document.createElement("div");
    othersGrid.className = "nav-drawer-grid others-grid";
    flatOthers.forEach(function (item) {
      var a = buildLink(item.href, item.label);
      othersGrid.appendChild(a);
    });

    drawer.appendChild(chaptersLabel);
    drawer.appendChild(chaptersGrid);
    drawer.appendChild(othersLabel);
    drawer.appendChild(othersGrid);
    document.body.appendChild(drawerOverlay);
    document.body.appendChild(drawer);

    // 需要排除在"背景冻结"范围外的两类元素：
    //   - drawerOverlay：承担点击空白处关闭的交互，冻结会导致这个
    //     关闭方式失效
    //   - 顶部 <header>：汉堡按钮嵌套其中，inert 只能整体作用于
    //     document.body 的直接子节点，若不排除整个 header，连
    //     "点击汉堡图标（此时已变形为关闭×）收起抽屉"这个符合直觉
    //     的常规操作也会一并失效。放行 header 不会破坏键盘焦点陷阱：
    //     下方的手动 Tab 循环只在抽屉自身的可聚焦元素范围内打转，
    //     与 header 是否被冻结无关，键盘用户依然不可能用 Tab 键
    //     跳出抽屉。
    var siteHeader = document.querySelector(".site-header");
    var drawerTrap = createFocusTrap(drawer, [drawerOverlay, siteHeader].filter(Boolean));

    function openDrawer() {
      drawer.classList.add("open");
      drawerOverlay.classList.add("open");
      burger.setAttribute("aria-expanded", "true");
      lockBodyScroll();
      drawerTrap.activate();
    }
    function closeDrawer() {
      drawer.classList.remove("open");
      drawerOverlay.classList.remove("open");
      burger.setAttribute("aria-expanded", "false");
      drawerTrap.deactivate();
      unlockBodyScroll();
      burger.focus({ preventScroll: true });
    }

    burger.addEventListener("click", function () {
      if (drawer.classList.contains("open")) closeDrawer();
      else openDrawer();
    });
    drawerOverlay.addEventListener("click", closeDrawer);
    drawer.addEventListener("click", function (e) {
      if (e.target.tagName === "A" || e.target.closest("a")) closeDrawer();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && drawer.classList.contains("open")) closeDrawer();
    });
  }

  // ============================================================
  // 1.5 跳转到正文（Skip Link）
  // 纯键盘用户此前从顶部品牌链接开始，要连续 Tab 过 6 个顶部导航
  // 入口才能进入 <main> 正文，体验低效。补一个默认视觉隐藏、仅在
  // 获得键盘焦点时才显示的"跳到正文"链接，作为整个页面 Tab 顺序的
  // 第二站（紧随品牌链接之后）。
  //
  // 跳转目标复用"本页大纲"第一项的 id（即第一个 section.block），
  // 而不是简单跳到 <main> 容器本身——后者会绕开 scroll-margin-top
  // 的偏移计算，导致标题被粘性顶栏遮挡一截；用 section.block 的 id
  // 能确保跳转落点与点击"本页大纲"链接时完全一致。
  // ============================================================

  function initSkipLink() {
    var main = document.querySelector("main");
    if (!main) return;
    var firstBlock = main.querySelector("section.block");
    if (!firstBlock) return;

    if (!firstBlock.id) {
      var h2 = firstBlock.querySelector(":scope > .section-head h2, :scope > h2");
      firstBlock.id = slugify(h2 ? h2.textContent : "content", {});
    }
    // 注意：不要在这里给 firstBlock 设置 tabindex="0"。真正的 Tab
    // 停靠点已经统一放在标题本身（.tab-anchor，见 initPageTOC），
    // Skip Link 靠锚点跳转机制定位到 firstBlock 即可正常工作，不
    // 需要 firstBlock 自身可被 Tab 到——否则会在"跳到正文"之后
    // 多出一个可以 Tab 到、但内容跨度可能很长的大容器停靠点，
    // 与"标题才是停靠点"的设计不一致。
    if (!firstBlock.hasAttribute("tabindex")) firstBlock.setAttribute("tabindex", "-1");

    // "跳到正文"的落点应该先经过页面大标题（.hero h1），而不是一步
    // 跨过标题直接扎进第一个小节——用户反馈这种"没看一眼大标题就被
    // 甩进正文"的体验很突兀。若 hero h1 存在，Skip Link 就指向它
    // （initHeroFocus 会保证它可被 Tab/锚点定位到）；只有在极少数
    // 没有 hero 区域的页面上才退回原来的"跳到第一个小节"逻辑。
    var heroH1 = document.querySelector(".hero h1");
    var skipTargetId = firstBlock.id;
    if (heroH1) {
      if (!heroH1.id) heroH1.id = "page-title";
      skipTargetId = heroH1.id;
    }

    var link = document.createElement("a");
    link.className = "skip-link";
    link.href = "#" + skipTargetId;
    link.textContent = "跳到正文";
    document.body.insertBefore(link, document.body.firstChild);
  }

  // ============================================================
  // 1.5 页面大标题（Hero）纳入 Tab 顺序
  // ============================================================
  // 每个页面顶部的深色"结界"大标题区域（.hero > h1）此前完全不在
  // Tab 顺序里：纯键盘用户从顶部导航 Tab 过去，会直接跳过这块区域、
  // 落进 <main> 的第一个小节标题，体感上像是"没看一眼页面标题就被
  // 甩进了正文"。这里让 hero 大标题本身成为一个天然的 Tab 停靠点，
  // 顺序落在"顶部导航"之后、"正文第一个小节标题"之前——与视觉上
  // 从上到下的阅读顺序完全一致。
  //
  // Skip Link（"跳到正文"）也复用这同一个标题作为落点（见
  // initSkipLink）：先看一眼页面大标题，再进入正文，体验更连贯。
  function initHeroFocus() {
    var h1 = document.querySelector(".hero h1");
    if (!h1) return;
    if (!h1.hasAttribute("tabindex")) {
      h1.setAttribute("tabindex", "0");
      h1.classList.add("tab-anchor");
    }
  }

  // ============================================================
  // 2. 页内大纲目录（自动生成）
  // ============================================================

  function slugify(text, usedIds) {
    var base = text
      .toLowerCase()
      .replace(/[·\/\\，。、"""''：:（）()【】\[\]{}!！?？,.]/g, "")
      .trim()
      .replace(/\s+/g, "-");
    if (!base) base = "section";
    var id = base;
    var i = 2;
    while (usedIds[id]) {
      id = base + "-" + i;
      i++;
    }
    usedIds[id] = true;
    return id;
  }

  function initPageTOC() {
    var main = document.querySelector("main");
    if (!main) return;

    var blocks = main.querySelectorAll("section.block");
    if (!blocks.length) return;

    var usedIds = {};
    var outline = []; // { id, text, level, el }

    // Tab 停靠点放在"内容容器"本身（section.block / .kcard /
    // .chart-frame / .person-card / .glossary-item / table.info-table /
    // .callout），而不是容器内部的标题文字——这是本轮修复的核心调整。
    //
    // 背景：更早一版方案把 tabindex 放在标题元素上（理由是 section.block
    // 展开高度可达 900-1300px，若把 tabindex 放在整个容器上，浏览器
    // 原生的 Tab 焦点滚动算法只保证目标"最小滚动量进入视口"，不像
    // 锚点跳转那样做顶部对齐，会导致停靠位置卡在容器中间）。但这个
    // 方案带来了三个新问题（用户反馈）：
    //   1) 像 .chart-frame（ECharts/Mermaid 图表）这种容器，可绑定的
    //      "标题元素"只有很小的一行说明文字（如"DOMAIN DISTRIBUTION"/
    //      "ECHARTS · XXX"），Tab 会停在这行小字上而不是真正定位到
    //      图表本身，观感上像是"图表本身完全 tab 不到"。
    //   2) .person-card 的 h3 只是人名，Tab 到人名而非整张卡片，用户
    //      预期是"卡片可以被 Tab 到"而非"人名可以被 Tab 到"。
    //   3) table.info-table、.callout 这类没有 h2/h3 子标题的容器，
    //      完全没有被 subHeads 选择器覆盖，导致整块内容 Tab 不到。
    //
    // 现在的解法：tabindex 回到容器本身，但同时修复"容器中间"的
    // 顶部对齐问题——用 focusin 监听强制 scrollIntoView（对齐到
    // scroll-margin-top），并额外解决了 .kcard 淡入前 visibility:hidden
    // 会让浏览器原生 Tab 直接跳过整张卡片（见下方 initReveal 的
    // Tab 预唤醒兜底）。标题本身仍标记为 .tab-anchor，只是不再持有
    // tabindex——它的作用变成"scrollIntoView 对齐时以标题为准"，
    // 而不是"标题本身可被 Tab 到"。
    //
    // 【修正】对齐参照物统一改为"容器自身"，不再优先用内部标题。
    // 原因（实测发现）：像 .person-card 这样的容器，标题（人名 h3）
    // 前面还有一行"阵营/身份"徽标（.p-role），若把 h3 顶到可视区
    // 顶部（scroll-margin-top: 84px），h3 上方的 .p-role 就会被向上
    // 推到 84px 以内、被 65px 高的粘性顶栏部分遮挡——这正是用户反馈
    // "人物卡顶部被遮住一截"的根因。.kcard/.chart-frame/.glossary-item
    // 同理，只是标题前没有额外内容、偏移量很小（10-30px），肉眼不
    // 容易察觉，但原理是一样的偏差。改成对齐容器自身后，容器的完整
    // 内边距（padding-top）会被保留在可视区顶部以下，不会再被顶栏
    // 遮挡任何内容。
    function markTabAnchor(container) {
      if (!container.hasAttribute("tabindex")) {
        container.setAttribute("tabindex", "0");
      }
      container.classList.add("tab-anchor");
    }

    blocks.forEach(function (block) {
      var h2 = block.querySelector(":scope > .section-head h2, :scope > h2");
      if (h2) {
        var h2Id = block.id || slugify(h2.textContent, usedIds);
        if (!block.id) block.id = h2Id;
        else usedIds[block.id] = true;
        markTabAnchor(block);
        outline.push({ id: block.id, text: h2.textContent.trim(), level: 2 });
      }

      // 子容器：知识卡片(.kcard)、图表(.chart-frame)、人物卡(.person-card)、
      // 术语条目(.glossary-item)、信息表格(table.info-table)、提示框
      // (.callout)——每一种都可能独立持有自己的标题（或完全没有标题，
      // 如表格/提示框），统一让"容器本身"进入 Tab 顺序。
      var containers = block.querySelectorAll(
        ".kcard, .chart-frame, .person-card, .glossary-item, table.info-table, .callout"
      );
      containers.forEach(function (container) {
        // 避免重复处理已经带 tabindex 的容器（理论上不会发生，防御性检查）
        if (container.hasAttribute("tabindex")) return;

        var h = container.querySelector(":scope > .kcard-head h3, :scope > h3, :scope .chart-title");
        var text = "";
        if (h) {
          h.childNodes.forEach(function (node) {
            if (node.nodeType === Node.TEXT_NODE) text += node.textContent;
          });
          text = text.trim();
          if (!text) text = h.textContent.trim();
        } else if (container.matches("table.info-table")) {
          var caption = container.previousElementSibling;
          text = "表格：" + (caption && /^H[1-6]$/.test(caption.tagName) ? caption.textContent.trim() : "数据对照");
        } else if (container.matches(".callout")) {
          var strongEl = container.querySelector("strong");
          text = strongEl ? strongEl.textContent.trim() : "补充说明";
        }
        if (!text) return;
        var cleanText = text.length > 30 ? text.slice(0, 30) + "…" : text;

        var subId = container.id || slugify(cleanText, usedIds);
        if (!container.id) container.id = subId;
        else usedIds[container.id] = true;

        markTabAnchor(container);
        // 只有真正携带独立标题（知识卡片/图表/人物卡/术语条目）的
        // 容器才纳入"本页大纲"列表——表格与提示框是辅助性内容，
        // 不需要出现在大纲导航里，但仍然可以被 Tab 到。
        if (h) {
          outline.push({ id: container.id, text: cleanText, level: 3 });
        }
      });
    });

    if (!outline.length) return;

    // ---- 构建触发按钮、遮罩、面板 ----
    var toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "toc-toggle";
    toggle.innerHTML =
      '<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h9" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg><span>本页大纲</span>';

    var overlay = document.createElement("div");
    overlay.className = "toc-overlay";

    var panel = document.createElement("div");
    panel.className = "toc-panel";
    panel.setAttribute("role", "navigation");
    panel.setAttribute("aria-label", "本页大纲目录");

    var head = document.createElement("div");
    head.className = "toc-panel-head";
    var title = document.createElement("h3");
    title.textContent = "本页大纲";
    var closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "toc-panel-close";
    closeBtn.setAttribute("aria-label", "关闭大纲");
    closeBtn.textContent = "\u00D7";
    head.appendChild(title);
    head.appendChild(closeBtn);

    var list = document.createElement("div");
    list.className = "toc-panel-list";
    outline.forEach(function (item) {
      var a = document.createElement("a");
      a.href = "#" + item.id;
      a.textContent = item.text;
      a.className = item.level === 2 ? "toc-h2" : "toc-h3";
      a.dataset.tocId = item.id;
      list.appendChild(a);
    });

    panel.appendChild(head);
    panel.appendChild(list);

    document.body.appendChild(overlay);
    document.body.appendChild(panel);
    document.body.appendChild(toggle);

    // overlay 承担点击空白处关闭的交互，需排除在背景冻结范围外；
    // toggle（本页大纲触发按钮）此刻本就不该被交互（面板已打开，
    // 唯一入口只剩关闭按钮/遮罩/Esc），无需特殊放行。
    var panelTrap = createFocusTrap(panel, [overlay]);

    function openPanel() {
      panel.classList.add("open");
      overlay.classList.add("open");
      lockBodyScroll();
      panelTrap.activate();
    }
    function closePanel() {
      panel.classList.remove("open");
      overlay.classList.remove("open");
      panelTrap.deactivate();
      unlockBodyScroll();
      toggle.focus({ preventScroll: true });
    }

    toggle.addEventListener("click", openPanel);
    closeBtn.addEventListener("click", closePanel);
    overlay.addEventListener("click", closePanel);
    list.addEventListener("click", function (e) {
      if (e.target.tagName === "A") closePanel();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && panel.classList.contains("open")) closePanel();
    });

    // 滚动一定距离后显示触发按钮
    var onScroll = function () {
      if (window.scrollY > 480) toggle.classList.add("visible");
      else toggle.classList.remove("visible");
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    // 滚动时高亮当前所在章节
    if ("IntersectionObserver" in window) {
      var idToLink = {};
      list.querySelectorAll("a").forEach(function (a) {
        idToLink[a.dataset.tocId] = a;
      });
      var targets = outline
        .map(function (item) { return document.getElementById(item.id); })
        .filter(Boolean);
      var tocObserver = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            var link = idToLink[entry.target.id];
            if (!link) return;
            if (entry.isIntersecting) {
              list.querySelectorAll("a.active").forEach(function (a) { a.classList.remove("active"); });
              link.classList.add("active");
            }
          });
        },
        { rootMargin: "-20% 0px -70% 0px", threshold: 0 }
      );
      targets.forEach(function (t) { tocObserver.observe(t); });
    }
  }

  // ============================================================
  // 3. Mermaid 统一初始化
  // ============================================================

  function initMermaid() {
    var nodes = Array.prototype.slice.call(document.querySelectorAll(".mermaid"));
    if (!nodes.length) return;

    function bindScrollHints() {
      var canvases = document.querySelectorAll(".mermaid-canvas");
      canvases.forEach(function (canvas) {
        var frame = canvas.closest(".chart-frame");
        if (!frame) return;

        function updateScrollHint() {
          var overflow = canvas.scrollWidth > canvas.clientWidth + 4;
          frame.classList.toggle("mermaid-scrollable", overflow);
          if (!overflow) return;
          var atStart = canvas.scrollLeft <= 4;
          var atEnd = canvas.scrollLeft + canvas.clientWidth >= canvas.scrollWidth - 4;
          frame.classList.toggle("at-start", atStart && !atEnd);
          frame.classList.toggle("at-end", atEnd && !atStart);
          frame.classList.toggle("mid", !atStart && !atEnd);
        }

        updateScrollHint();
        canvas.addEventListener("scroll", updateScrollHint, { passive: true });
        window.addEventListener("resize", updateScrollHint);
        setTimeout(updateScrollHint, 300);
      });
    }

    loadEsm("mermaid", CDN_LIBS.mermaid, 4500)
      .then(function (mod) {
        var mermaid = mod.default || mod;
        mermaid.initialize({
          startOnLoad: false,
          theme: "base",
          // 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）
          layout: "dagre",
          look: "classic",
          themeVariables: {
            primaryColor: "#f3ecd8",
            primaryTextColor: "#3a3a38",
            primaryBorderColor: "#d97a3d",
            lineColor: "#666652",
            fontFamily: "Noto Sans SC, sans-serif",
            fontSize: "14px"
          },
          flowchart: {
            useMaxWidth: false,
            htmlLabels: true,
            minNodeWidth: 0,
            wrappingWidth: 200
          }
        });
        return mermaid.run({ nodes: nodes }).then(bindScrollHints);
      })
      .catch(function () {
        nodes.forEach(function (n) {
          showChartFallback(n, "〔流程图需联网加载 Mermaid 后渲染，离线时请阅本节文字说明〕");
        });
      });
  }

  // ============================================================
  // 4. 滚动浮现（分组交错）
  // ============================================================

  function initReveal() {
    var items = document.querySelectorAll(".kcard, .reveal, .chart-frame, .glossary-item, .person-card, .part-card");
    if (!items.length) return;

    // 若 URL 自带锚点：
    // 1) 让该目标元素立即跳过渐现动画（CSS 的 :target 伪类已在渲染最早期
    //    生效，这里补上 JS 类是为了防止用户之后又滚离、IntersectionObserver
    //    重新判定它不可见等边界情况）。
    // 2) 用双重 requestAnimationFrame 在浏览器完成一次真正的布局与绘制之后，
    //    重新执行一次滚动定位。原因：顶部导航、页脚等内容都是本文件用 JS
    //    动态注入的，浏览器在解析 URL 锚点的最早期就会做一次滚动尝试，但此时
    //    这些动态内容可能还未完成布局，算出的滚动距离并不准确；只等一帧
    //    （requestAnimationFrame）往往还不够，需要两帧才能保证样式重新计算
    //    与实际绘制都已经完成，滚动位置才会与 scroll-margin-top 精确对齐。
    var hashTarget = window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    if (hashTarget) {
      hashTarget.classList.add("in-view");
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          hashTarget.scrollIntoView({ block: "start", behavior: "instant" });
        });
      });
    }

    var prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      items.forEach(function (el) { el.classList.add("in-view"); });
      return;
    }

    if (!("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("in-view"); });
      return;
    }

    var groups = {};
    items.forEach(function (el) {
      var parent = el.closest("section") || document.body;
      var key = parent.dataset.revealGroup || (parent.id || "default");
      if (!groups[key]) groups[key] = [];
      groups[key].push(el);
    });

    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            var el = entry.target;
            var group = groups[Object.keys(groups).find(function (k) { return groups[k].indexOf(el) !== -1; })] || [el];
            var idx = group.indexOf(el);
            var delay = Math.min(idx % 6, 5) * 90;
            setTimeout(function () { el.classList.add("in-view"); }, delay);
            observer.unobserve(el);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -60px 0px" }
    );

    items.forEach(function (el) { observer.observe(el); });

    // ------------------------------------------------------------
    // 关键修复：淡入动画的 visibility:hidden 与键盘 Tab 的死锁
    // ------------------------------------------------------------
    // .kcard（以及 .reveal / .part-card）在淡入之前设有 visibility:hidden
    // （见 style.css 中的说明：目的是防止"看不见却能 Tab 到"的幽灵焦点）。
    // 但这引出一个相反方向的严重问题：visibility:hidden 的元素会被浏览器
    // 原生 Tab 机制**直接跳过、无法获得焦点**，即使它自己或子元素显式
    // 设了 tabindex="0" 也无效。也就是说，只要一张知识卡片还没有被
    // IntersectionObserver 判定"滚动进入视口"，它在纯键盘 Tab 遍历中
    // 就是彻底不可达的——快速连续按 Tab 的用户，滚动速度经常跟不上
    // Tab 光标的移动速度，会在毫无预兆的情况下"卡住"或直接跳过一整
    // 批卡片。
    //
    // 解决方法：在 keydown 的捕获阶段监听 Tab 键（此时浏览器还没有
    // 开始计算下一个可聚焦元素），一旦按下 Tab 就立即把所有仍处于
    // hidden 状态的卡片全部标记为 in-view——用户体验上等同于"一旦
    // 开始用键盘导航，所有卡片直接以最终状态呈现，不再挡路"，正确性
    // 优先于淡入动画的观赏性（对纯鼠标/触摸滚动用户完全没有影响，
    // 交错淡入动画照常播放）。
    document.addEventListener(
      "keydown",
      function (e) {
        if (e.key !== "Tab") return;
        items.forEach(function (el) {
          if (!el.classList.contains("in-view")) {
            el.classList.add("in-view");
            observer.unobserve(el);
          }
        });
      },
      true
    );

    // 兜底：以防万一某个元素是通过程序化 focus()（而非真实 Tab 按键）
    // 获得焦点（例如锚点跳转后的自动聚焦），同样立即补上 in-view。
    document.addEventListener("focusin", function (e) {
      var target = e.target.closest(".kcard, .reveal, .chart-frame, .glossary-item, .person-card, .part-card, table.info-table, .callout");
      if (target && !target.classList.contains("in-view")) {
        target.classList.add("in-view");
        observer.unobserve(target);
      }
    });

    // 强制补齐 Tab 焦点滚动的顶部对齐：浏览器原生的 Tab 键盘焦点
    // 滚动算法只保证目标"进入视口"（最小滚动量），不会像锚点跳转
    // 那样遵守 scroll-margin-top 做顶部精确对齐——经过实测验证，
    // 同一个目标用 URL hash 跳转能精确停在预期偏移量，但用真实
    // Tab 键触发只会挪动很小的距离、可能让容器停在视口中间某一截。
    // 这里在任何 .tab-anchor 容器获得焦点时，主动追加一次
    // scrollIntoView，确保每次 Tab 停靠都能完整看到容器从顶部
    // padding 开始的完整内容。
    //
    // 对齐参照物统一用容器自身，不用内部标题——如果用标题对齐，
    // 标题上方若还有其他内容（如人物卡的"阵营/身份"徽标、知识卡片
    // 的编号/标签），会被一并推到可视区顶部以上、被粘性顶栏遮挡。
    // 用容器自身对齐，容器的顶部内边距会完整保留在顶栏下方。
    //
    // 用 behavior: "smooth" 而非 "instant"：与页面其余所有滚动行为
    // （锚点跳转、返回顶部、本页大纲跳转）保持一致的过渡观感——若
    // 用 instant，画面会在浏览器原生"最小滚动"和这里补的"精确对齐"
    // 之间产生一次生硬的二次跳变，体感非常突兀。经实测验证：即使
    // 连续快速按 Tab（每次间隔仅 20ms）连续触发多次 smooth 滚动，
    // 浏览器会自动接管并合并为一次连续动画，最终仍能正确停在每个
    // 目标容器的精确偏移量上，不会因为动画排队而滚动过头或迟滞。
    var reduceMotionForScroll = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.addEventListener("focusin", function (e) {
      var el = e.target;
      if (!el.classList || !el.classList.contains("tab-anchor")) return;
      el.scrollIntoView({
        block: "start",
        behavior: reduceMotionForScroll ? "instant" : "smooth"
      });
    });

    // ------------------------------------------------------------
    // 焦点被粘性顶栏遮挡的兜底修复（反向 Shift+Tab 场景）
    // ------------------------------------------------------------
    // 上面的 .tab-anchor 对齐只覆盖"大容器"（section/kcard/图表等）。
    // 但页面上还散布着大量普通的行内链接（如知识卡片内"→ 术语全解：
    // XXX"的跳转链接），它们不属于 .tab-anchor，本身在文档流里、
    // 高度只有一行，浏览器认为它已经"完全在视口内"就不会触发任何
    // 滚动——但由于顶部导航栏是 position:sticky 且悬浮在内容之上，
    // 一个 y 坐标为正但小于顶栏高度的元素，视觉上其实被顶栏部分或
    // 完全遮住。实测验证：反向 Shift+Tab 到这样的链接时，纯键盘
    // 用户会觉得"焦点突然消失了"——键盘光标确实移动到了该链接，
    // 但看不到任何视觉反馈。
    //
    // 修复：任何元素获得焦点后，检查它的可视矩形是否被顶栏遮挡
    // （矩形顶部落在顶栏高度以内），如果是就主动向上滚动一点，让
    // 整个焦点元素完全露出在顶栏下方。用 requestAnimationFrame 等
    // 一帧，确保上面 .tab-anchor 的 scrollIntoView（如果同时触发）
    // 已经开始执行，避免两个滚动动作互相打架。
    var headerEl = document.querySelector(".site-header");
    document.addEventListener("focusin", function (e) {
      var el = e.target;
      if (el.classList && el.classList.contains("tab-anchor")) return; // 已由上面的逻辑处理
      requestAnimationFrame(function () {
        var headerHeight = headerEl ? headerEl.getBoundingClientRect().height : 0;
        var rect = el.getBoundingClientRect();
        if (rect.top < headerHeight && rect.top >= -headerHeight) {
          var delta = rect.top - headerHeight - 8; // 顶栏下方留 8px 呼吸间距
          window.scrollBy({
            top: delta,
            behavior: reduceMotionForScroll ? "instant" : "smooth"
          });
        }
      });
    });
  }

  // ============================================================
  // 5. 返回顶部
  // ============================================================

  function initBackToTop() {
    var btn = document.querySelector(".back-to-top");
    if (!btn) return;
    var onScroll = function () {
      if (window.scrollY > 480) btn.classList.add("visible");
      else btn.classList.remove("visible");
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    btn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  // ============================================================
  // 6. 公共页脚注入（各页只需留一个空 <footer class="site-footer">）
  // ============================================================

  function initFooter() {
    var footer = document.querySelector(".site-footer");
    if (!footer) return;
    footer.innerHTML = SSY_FOOTER_HTML;
  }

  // ============================================================
  // 7. 全站"上一篇 / 下一篇"翻页导航
  // 只在留有 <div id="part-pager-slot"></div> 占位符的页面注入。
  //
  // 序列覆盖全站正文与辅助页：六部 → 前传 → 人物图鉴 → 术语全解 →
  // 改编对照 → 参考文献，首尾均回到手册首页，形成一个完整的阅读闭环：
  //   - 序列最前（第一部之前）：引导返回手册首页重新选择部卷
  //   - 正文→辅助页的转折点（前传之后）：措辞改为"延伸阅读"，
  //     提示接下来进入的是查阅性质的资料页而非叙事正文
  //   - 序列最后（参考文献之后）：同样引导返回手册首页，
  //     不做"到此结束"式的死路，鼓励读者从头选读其他部分
  // 每个目标额外附一行内容简介（复用首页卡片/导航同款文案），
  // 让读者点击前就能判断"上一篇/下一篇"是否是自己想看的内容。
  // ============================================================

  function initPartPager() {
    var slot = document.getElementById("part-pager-slot");
    if (!slot) return;

    var sequence = SSY_NAV.chapters.concat([SSY_NAV.prequel]).concat(SSY_NAV.others);
    var idx = -1;
    for (var i = 0; i < sequence.length; i++) {
      if (sequence[i].href === CURRENT_FILE) { idx = i; break; }
    }
    if (idx === -1) return;

    var homeItem = {
      href: "index.html",
      label: "手册首页",
      desc: "回到目录，重新选择想要阅读的部卷或辅助页。"
    };

    var prevItem = idx > 0 ? sequence[idx - 1] : null;
    var nextItem = idx < sequence.length - 1 ? sequence[idx + 1] : null;

    var prevLabel = "上一篇";
    var nextLabel = "下一篇";

    if (!prevItem) {
      prevLabel = "返回";
      prevItem = homeItem;
    }
    if (!nextItem) {
      nextLabel = "返回";
      nextItem = homeItem;
    } else if (sequence[idx].href === SSY_NAV.prequel.href) {
      // 前传 → 人物图鉴，是"叙事正文"进入"查阅性辅助页"的转折点
      nextLabel = "延伸阅读";
    }

    var pager = document.createElement("nav");
    pager.className = "part-pager";
    pager.setAttribute("aria-label", "部卷翻页导航");

    function resolveTitle(item) {
      return item.num ? (item.num + " · " + item.title) : item.label;
    }

    function buildSide(item, dir, label) {
      var a = document.createElement("a");
      a.href = item.href;
      a.className = "part-pager-item part-pager-" + dir;
      a.rel = dir;
      var arrow = document.createElement("span");
      arrow.className = "pp-arrow";
      arrow.setAttribute("aria-hidden", "true");
      arrow.textContent = dir === "prev" ? "←" : "→";
      var text = document.createElement("span");
      text.className = "pp-text";
      var labelEl = document.createElement("span");
      labelEl.className = "pp-label";
      labelEl.textContent = label;
      var title = document.createElement("span");
      title.className = "pp-title";
      title.textContent = resolveTitle(item);
      text.appendChild(labelEl);
      text.appendChild(title);
      if (item.desc) {
        var desc = document.createElement("span");
        desc.className = "pp-desc";
        desc.textContent = item.desc;
        text.appendChild(desc);
      }
      if (dir === "prev") {
        a.appendChild(arrow);
        a.appendChild(text);
      } else {
        a.appendChild(text);
        a.appendChild(arrow);
      }
      return a;
    }

    pager.appendChild(buildSide(prevItem, "prev", prevLabel));
    pager.appendChild(buildSide(nextItem, "next", nextLabel));
    slot.replaceWith(pager);
  }

  document.addEventListener("DOMContentLoaded", function () {
    initNav();
    initHeroFocus();
    initPageTOC();
    initSkipLink();
    initMermaid();
    flushEChartsQueue();
    initReveal();
    initBackToTop();
    initFooter();
    initPartPager();
  });
})();
