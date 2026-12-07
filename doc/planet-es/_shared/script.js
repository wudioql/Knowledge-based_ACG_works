/* ==========================================================================
   星空清理者 · 知识手册 —— 作品交互脚本
   按本作品「任务控制台 / 飞行日志」形态定制，非复制他作。
   功能：移动端导航抽屉、三方对照标签页（手机端）、回到顶部、
        当前页高亮、ECharts 响应式重绘。
   ========================================================================== */
(function () {
  "use strict";

  /* —— 0. CDN 单点按需加载（方案 B：主源 jsdelivr + 同构镜像 fastly 兜底） —— */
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

  function fallbackChartNode(node, fallbackLabel) {
    if (!node || node.dataset.fallbackShown) return;
    node.dataset.fallbackShown = "1";
    node.hidden = true;
    var summary = node.getAttribute("aria-label") || fallbackLabel;
    if (summary && node.parentNode) {
      var p = document.createElement("p");
      p.className = "pl-chart-fallback";
      p.style.cssText = "margin:0 0 .5rem;font-size:.88rem;line-height:1.65;color:var(--pl-muted,#556270);";
      p.textContent = "〔离线/CDN 未就绪，已切换为文字摘要〕" + summary;
      node.parentNode.insertBefore(p, node);
    }
  }

  function initMermaid() {
    var nodes = Array.prototype.slice.call(document.querySelectorAll(".mermaid"));
    if (!nodes.length) return;
    loadEsm("mermaid", CDN_LIBS.mermaid, 4500)
      .then(function (mod) {
        var mermaid = mod.default || mod;
        mermaid.initialize({
          startOnLoad: false,
          theme: "base",
          // 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）
          layout: "dagre",
          look: "classic",
          flowchart: { useMaxWidth: false, minNodeWidth: 0, wrappingWidth: 200 },
          themeVariables: {
            primaryColor: "#e8f4f7",
            primaryTextColor: "#14203a",
            primaryBorderColor: "#0c84a0",
            lineColor: "#0c84a0",
            secondaryColor: "#ddf0f4",
            tertiaryColor: "#ddf0f4",
            fontFamily: "Orbitron, Noto Sans SC, sans-serif",
            fontSize: "13px"
          }
        });
        return mermaid.run({ nodes: nodes });
      })
      .catch(function () {
        nodes.forEach(function (n) { fallbackChartNode(n, "流程图需联网加载 Mermaid 后渲染。"); });
      });
  }

  function flushEChartsQueue() {
    var q = window.__plChartQueue;
    if (!Array.isArray(q) || !q.length) return;
    var tasks = q.splice(0, q.length);
    loadScript("echarts", CDN_LIBS.echarts, "echarts", 4500)
      .then(function (echarts) {
        tasks.forEach(function (fn) {
          if (typeof fn === "function") {
            try { fn(echarts); } catch (e) {}
          }
        });
        requestAnimationFrame(function () {
          (window.__plCharts || []).forEach(function (c) { try { c.resize(); } catch (e) {} });
        });
      })
      .catch(function () {
        document.querySelectorAll(".pl-echart").forEach(function (el) {
          if (!el.firstChild) fallbackChartNode(el, "统计图需联网加载 ECharts 后渲染。");
        });
      });
  }

  window.__plRunCharts = flushEChartsQueue;

  /* —— 1. 移动端导航抽屉 —— */
  function initNavDrawer() {
    var shell = document.querySelector(".pl-shell");
    var toggle = document.querySelector(".pl-menu-toggle");
    var scrim = document.querySelector(".pl-nav-scrim");
    if (!shell || !toggle) return;

    function close() { shell.classList.remove("is-nav-open"); toggle.setAttribute("aria-expanded", "false"); }
    function open() { shell.classList.add("is-nav-open"); toggle.setAttribute("aria-expanded", "true"); }

    toggle.addEventListener("click", function () {
      shell.classList.contains("is-nav-open") ? close() : open();
    });
    if (scrim) scrim.addEventListener("click", close);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    // 点击导航项后关闭（移动端）
    document.querySelectorAll(".pl-nav a").forEach(function (a) {
      a.addEventListener("click", function () { if (window.innerWidth < 1024) close(); });
    });
  }

  /* —— 2. 三方对照：手机端标签页切换 —— */
  function initCompareTabs() {
    document.querySelectorAll(".pl-compare").forEach(function (block) {
      var tabs = block.querySelector(".pl-compare-tabs");
      var cols = block.querySelector(".pl-cols");
      if (!tabs || !cols) return;
      var buttons = tabs.querySelectorAll("button");

      function show(target) {
        cols.classList.add("is-tabbed");
        cols.querySelectorAll(".pl-col").forEach(function (c) {
          c.classList.toggle("is-shown", c.getAttribute("data-pane") === target);
        });
        buttons.forEach(function (b) {
          b.setAttribute("aria-selected", b.getAttribute("data-target") === target ? "true" : "false");
        });
      }
      buttons.forEach(function (b) {
        b.addEventListener("click", function () { show(b.getAttribute("data-target")); });
      });

      // 依据视口初始化（仅手机端启用标签模式）
      var mq = window.matchMedia("(max-width: 767px)");
      function sync() {
        if (mq.matches) { show("anime"); }
        else {
          cols.classList.remove("is-tabbed");
          cols.querySelectorAll(".pl-col").forEach(function (c) { c.classList.remove("is-shown"); });
        }
      }
      mq.addEventListener ? mq.addEventListener("change", sync) : mq.addListener(sync);
      sync();
    });
  }

  /* —— 3. 回到顶部 —— */
  function initBackToTop() {
    var btn = document.querySelector(".pl-totop");
    if (!btn) return;
    window.addEventListener("scroll", function () {
      btn.classList.toggle("is-visible", window.scrollY > 600);
    }, { passive: true });
    btn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  /* —— 4. 当前页导航高亮 —— */
  function initActiveNav() {
    var here = location.pathname.split("/").pop() || "index.html";
    document.querySelectorAll(".pl-nav a").forEach(function (a) {
      var href = (a.getAttribute("href") || "").split("/").pop().split("#")[0];
      if (href === here) a.classList.add("is-active");
    });
  }

  /* —— 5. ECharts：响应式重绘（图表实例由各页注册到 window.__plCharts）—— */
  function initChartResize() {
    window.__plCharts = window.__plCharts || [];
    var t;
    window.addEventListener("resize", function () {
      clearTimeout(t);
      t = setTimeout(function () {
        window.__plCharts.forEach(function (c) { try { c.resize(); } catch (e) {} });
      }, 180);
    });
  }

  /* —— 6. 飞行日志：滚动生长动画 (Intersection Observer) —— */
  function initLogReveal() {
    if (!('IntersectionObserver' in window)) return;
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
        }
      });
    }, { threshold: 0.15 });

    document.querySelectorAll(".pl-log").forEach(function (log) {
      observer.observe(log);
    });
  }

  /* —— 7. 页面大纲伸缩 (HUD Outline) —— */
  function initOutlineToggle() {
    var outline = document.querySelector(".pl-outline");
    var trigger = document.querySelector(".pl-outline-trigger");
    if (!outline || !trigger) return;

    trigger.addEventListener("click", function (e) {
      e.stopPropagation();
      outline.classList.toggle("is-expanded");
    });

    // 点击大纲链接后自动收起
    outline.querySelectorAll("a").forEach(function (a) {
      a.addEventListener("click", function () {
        if (window.innerWidth < 1440) {
          outline.classList.remove("is-expanded");
        }
      });
    });

    // 点击页面其他区域收起
    document.addEventListener("click", function (e) {
      if (!outline.contains(e.target)) {
        outline.classList.remove("is-expanded");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initNavDrawer();
    initCompareTabs();
    initBackToTop();
    initActiveNav();
    initChartResize();
    initMermaid();
    flushEChartsQueue();
    initLogReveal();
    initOutlineToggle();
  });
})();
