/* ACGN 手册共享脚本骨架
 *
 * 设计前提（见 references/accessibility-and-charts.md 第 4 节）：
 * 不假设「内联脚本一定晚于本文件执行」。所有能力都做成
 * 「自动发现 + 幂等绑定」，页面里只放数据和一次注册调用。
 *
 * 引入方式：<script defer src="_shared/script.js"></script>
 */
(function () {
  'use strict';

  /* ---------- 1. 筛选：原生 button + aria-pressed 同步 ---------- */
  function bindFilters(root) {
    root.querySelectorAll('.filter-bar:not([data-bound])').forEach(function (bar) {
      bar.dataset.bound = '1';
      var buttons = Array.prototype.slice.call(bar.querySelectorAll('button[data-filter]'));
      var scope = document.querySelector(bar.dataset.target || '#terms') || document;
      var status = document.querySelector('[data-filter-status]');

      buttons.forEach(function (btn) {
        btn.addEventListener('click', function () {
          var tag = btn.dataset.filter;
          // aria-pressed 是状态真源；CSS 靠它上色，不另设只有视觉的 class
          buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b === btn)); });
          var items = scope.querySelectorAll('[data-tags]');
          var shown = 0;
          items.forEach(function (item) {
            var match = tag === 'all' || (item.dataset.tags || '').split(/\s+/).indexOf(tag) !== -1;
            // 用 hidden 属性而不是 opacity/max-height：同步移出 Tab 顺序与可访问性树
            item.hidden = !match;
            if (match) shown++;
          });
          if (status) status.textContent = '显示 ' + shown + ' 条' + (tag === 'all' ? '（全部）' : '');
        });
      });
    });
  }

  /* ---------- 2. 目录高亮：用文档坐标，不用 offsetTop ---------- */
  function bindToc(root) {
    root.querySelectorAll('[data-toc]:not([data-bound])').forEach(function (toc) {
      toc.dataset.bound = '1';
      var links = Array.prototype.slice.call(toc.querySelectorAll('a[href^="#"]'));
      if (!links.length) return;

      var targets = links
        .map(function (a) {
          var el = document.querySelector(a.getAttribute('href'));
          return el ? { link: a, el: el } : null;
        })
        .filter(Boolean);

      function positions() {
        return targets.map(function (t) {
          return {
            link: t.link,
            // getBoundingClientRect().top + scrollY 是文档坐标；
            // offsetTop 相对 offsetParent，嵌套定位容器里会失真
            top: t.el.getBoundingClientRect().top + window.scrollY,
          };
        });
      }

      var cache = positions();
      var ticking = false;

      function update() {
        var y = window.scrollY + window.innerHeight * 0.25;
        var current = cache[0];
        cache.forEach(function (p) { if (p.top <= y) current = p; });
        links.forEach(function (a) { a.removeAttribute('aria-current'); });
        // 页内区块用 aria-current="true"；"page" 是留给「当前整个页面」的专属值
        if (current) current.link.setAttribute('aria-current', 'true');
        ticking = false;
      }

      window.addEventListener('scroll', function () {
        if (!ticking) { ticking = true; requestAnimationFrame(update); }
      }, { passive: true });
      window.addEventListener('resize', function () { cache = positions(); update(); });
      update();
    });
  }

  /* ---------- 3. 锚点跳转后焦点跟随（WAI-ARIA APG 标准做法） ---------- */
  function bindAnchorFocus(root) {
    root.querySelectorAll('a[href^="#"]:not([data-bound])').forEach(function (a) {
      a.dataset.bound = '1';
      a.addEventListener('click', function () {
        var target = document.querySelector(a.getAttribute('href'));
        if (!target) return;
        // tabindex="-1"：可被脚本聚焦，但不进入正常 Tab 遍历顺序
        if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
        requestAnimationFrame(function () { target.focus({ preventScroll: true }); });
      });
    });
  }

  /* ---------- 4. 折叠：视觉隐藏与键盘可达性同步 ---------- */
  function bindDisclosure(root) {
    root.querySelectorAll('[data-disclosure]:not([data-bound])').forEach(function (btn) {
      btn.dataset.bound = '1';
      var panel = document.getElementById(btn.getAttribute('aria-controls'));
      if (!panel) return;
      function setOpen(open) {
        btn.setAttribute('aria-expanded', String(open));
        if (open) {
          panel.hidden = false;
          panel.inert = false;
        } else {
          // 边界情况：焦点正停在即将隐藏的子树内，必须先移交，
          // 否则设 inert 的瞬间焦点被静默丢给 <body>，用户找不到光标
          if (panel.contains(document.activeElement)) btn.focus();
          panel.inert = true;
          panel.hidden = true;
        }
      }
      btn.addEventListener('click', function () { setOpen(panel.hidden); });
      // 抽屉形态（body[data-outline="drawer"]）的目录额外补两件事：Esc 收起、
      // 点了锚点就收起。常驻侧栏不做这两件事——把一直可见的面板收掉会打断阅读。
      if (document.body.dataset.outline === 'drawer' && panel.classList.contains('toc')) {
        setOpen(false);   // 初始收起：状态由脚本建立，标记里不写 hidden（无 JS 时目录仍可读）
        btn.hidden = false;   // 按钮同样由脚本亮出：脚本不在时它是个点了没反应的空按钮
        document.addEventListener('keydown', function (e) {
          if (e.key === 'Escape' && !panel.hidden) { setOpen(false); btn.focus(); }
        });
        panel.addEventListener('click', function (e) {
          if (e.target.closest && e.target.closest('a[href^="#"]')) setOpen(false);
        });
      }
    });
  }

  /* ---------- 5. JS 库 CDN 单点按需加载与图表注册（方案 B） ----------
   * 约定：全手册所有外部 JS 库 URL 只写在此处常量表，HTML 页面不写外部 <script src> 或内联 import。
   * 主源统一使用 cdn.jsdelivr.net（锁具体三位小版本），可选配同构镜像 fastly.jsdelivr.net 兜底；
   * 禁用扁平目录或易滞后的源（如 staticfile.org）。仅在页面确实存在图表/容器时按需拉取，
   * 明确报错（.catch）与长时间挂起（Promise.race 超时）两种失败模式都要回退到可读文字降级。
   */
  var CDN_LIBS = {
    echarts: [
      'https://cdn.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js',
      'https://fastly.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js',
    ],
    mermaid: [
      'https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs',
      'https://fastly.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs',
    ],
  };

  var libPromises = Object.create(null);

  function loadScriptWithFallback(key, urls, globalName, timeoutMs) {
    if (globalName && window[globalName]) return Promise.resolve(window[globalName]);
    if (libPromises[key]) return libPromises[key];
    var list = Array.isArray(urls) ? urls : [urls];
    var ms = timeoutMs || 4500;
    libPromises[key] = list.reduce(function (chain, url) {
      return chain.catch(function () {
        return withTimeout(new Promise(function (resolve, reject) {
          var s = document.createElement('script');
          s.src = url;
          s.async = true;
          s.onload = function () {
            if (!globalName || window[globalName]) resolve(globalName ? window[globalName] : true);
            else reject(new Error(key + '-missing-global'));
          };
          s.onerror = function () { reject(new Error(key + '-load-error')); };
          document.head.appendChild(s);
        }), ms);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  function loadEsmWithFallback(key, urls, timeoutMs) {
    if (libPromises[key]) return libPromises[key];
    var list = Array.isArray(urls) ? urls : [urls];
    var ms = timeoutMs || 4500;
    libPromises[key] = list.reduce(function (chain, url) {
      return chain.catch(function () {
        return withTimeout(import(url), ms);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  var chartRenderers = Object.create(null);

  function showFallback(holder) {
    var fb = document.getElementById(holder.id + '-fallback') ||
             (holder.parentElement && holder.parentElement.querySelector('.chart-fallback'));
    if (fb) fb.hidden = false;
    holder.hidden = true;
  }

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise(function (_, reject) {
        // 覆盖「网络长时间挂起但不报错」这种失败模式；
        // 只写 .catch() 只能覆盖「明确报错」那一种
        setTimeout(function () { reject(new Error('chart-timeout')); }, ms || 6000);
      }),
    ]);
  }

  function ensureECharts() {
    return loadScriptWithFallback('echarts', CDN_LIBS.echarts, 'echarts', 4500);
  }

  function renderMermaid(root) {
    var nodes = Array.prototype.slice.call(root.querySelectorAll('.mermaid:not([data-bound])'));
    if (!nodes.length) return;
    nodes.forEach(function (n) { n.dataset.bound = '1'; });
    loadEsmWithFallback('mermaid', CDN_LIBS.mermaid, 4500)
      .then(function (mod) {
        var mermaid = mod.default || mod;
        mermaid.initialize({
          startOnLoad: false,
          theme: 'base',
          // 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）
          layout: 'dagre',
          look: 'classic',
          flowchart: { useMaxWidth: false, minNodeWidth: 0, wrappingWidth: 200 },
        });
        return mermaid.run({ nodes: nodes });
      })
      .catch(function () {
        nodes.forEach(showFallback);
      });
  }

  function renderCharts(root) {
    root.querySelectorAll('[data-chart]:not([data-bound])').forEach(function (holder) {
      holder.dataset.bound = '1';
      var kind = holder.dataset.chart;
      var renderer = chartRenderers[kind];
      if (!renderer) { showFallback(holder); return; }
      try {
        withTimeout(Promise.resolve(renderer(holder)), 6000).catch(function () { showFallback(holder); });
      } catch (e) {
        showFallback(holder);
      }
    });
    renderMermaid(root);
  }

  /* ---------- 6. 横向滚动容器：补齐键盘语义 ---------- */
  // —— 回到顶部（与部署注入的返回主页按钮同列堆叠，位置见 style.css 的保留区变量）——
  function bindBackToTop(root) {
    var btn = root.querySelector('.back-to-top[data-bound]') ? null : root.querySelector('.back-to-top');
    if (!btn) return;
    btn.setAttribute('data-bound', '1');
    var THRESHOLD = 400;
    var toggle = function () {
      btn.classList.toggle('is-visible', (window.scrollY || document.documentElement.scrollTop) > THRESHOLD);
    };
    toggle();
    window.addEventListener('scroll', toggle, { passive: true });
    btn.addEventListener('click', function () {
      var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
      var main = document.querySelector('main');
      if (main && main.focus) main.focus({ preventScroll: true });
    });
  }

  function bindScrollRegions(root) {
    root.querySelectorAll('.scroll-x:not([data-bound])').forEach(function (el) {
      el.dataset.bound = '1';
      // 浏览器对「可聚焦的可滚动容器」有原生方向键滚动支持，不需要额外 JS
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.hasAttribute('role')) el.setAttribute('role', 'region');
      if (!el.hasAttribute('aria-label')) el.setAttribute('aria-label', '可横向滚动区域');
    });
  }

  /* ---------- 统一入口：幂等，可重复调用 ---------- */
  function bindAll(root) {
    root = root || document;
    bindFilters(root);
    bindToc(root);
    bindAnchorFocus(root);
    bindDisclosure(root);
    bindBackToTop(root);
    bindScrollRegions(root);
    renderCharts(root);
  }

  window.handbook = {
    bindAll: bindAll,
    ensureECharts: ensureECharts,
    registerChart: function (kind, fn) { chartRenderers[kind] = fn; renderCharts(document); },
  };

  if (Array.isArray(window.__handbookQueue)) {
    window.__handbookQueue.forEach(function (fn) {
      if (typeof fn === 'function') fn(window.handbook);
    });
    window.__handbookQueue.length = 0;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { bindAll(document); });
  } else {
    bindAll(document);
  }
})();
