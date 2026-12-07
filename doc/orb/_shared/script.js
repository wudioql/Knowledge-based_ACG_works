/* ============================================================
   《地。-关于地球的运动-》作品知识点手册 —— 共享交互脚本
   原则：
   · 无依赖、无构建；ECharts / Mermaid 缺失时页面仍完整可读
   · 只动 transform / opacity；尊重 prefers-reduced-motion
   · 图表懒初始化（进入视口才 init），窗口 resize 统一节流处理
   ============================================================ */
(function () {
  'use strict';

  /* ---------- CDN 单点按需加载（方案 B：主源 jsdelivr + 同构镜像 fastly 兜底） ---------- */
  var CDN_LIBS = {
    echarts: [
      'https://cdn.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js',
      'https://fastly.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js'
    ],
    mermaid: [
      'https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs',
      'https://fastly.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs'
    ]
  };
  var libPromises = Object.create(null);
  var echartsState = 'idle'; // idle | loading | ready | failed

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise(function (_, reject) {
        setTimeout(function () { reject(new Error('cdn-timeout')); }, ms || 4500);
      })
    ]);
  }

  function loadScript(key, urls, globalName, ms) {
    if (globalName && window[globalName]) return Promise.resolve(window[globalName]);
    if (libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function (chain, url) {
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
        }), ms || 4500);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  function loadEsm(key, urls, ms) {
    if (libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function (chain, url) {
      return chain.catch(function () {
        return withTimeout(import(url), ms || 4500);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  function markVizFailed(el, noteText) {
    var viz = el && el.closest ? el.closest('.viz') : null;
    if (viz) {
      viz.classList.add('chart-failed');
      if (noteText && !viz.querySelector('.viz__static') && !viz.querySelector('.viz__offline-note')) {
        var p = document.createElement('p');
        p.className = 'viz__offline-note';
        p.style.cssText = 'margin:.5rem 0 0;font-size:.86rem;color:#B4B6A8;font-style:italic;';
        p.textContent = noteText;
        viz.appendChild(p);
      }
    }
  }

  var CHI = (window.CHI = window.CHI || {});

  /* 与 style.css 的 token 保持一致，供图表取色 */
  CHI.THEME = {
    inkDeep: '#242E42',
    inkPanel: '#2C3750',
    inkLine: '#46546F',
    vellum: '#F1E7CD',
    vellumDim: '#D4C9AF',
    vellumFaint: '#B4B6A8',
    cinnabar: '#F7674A',
    cinnabarSoft: '#FF9C86',
    gold: '#E9C05A',
    goldSoft: '#F4D98F',
    azurite: '#82AECB',
    azuriteSoft: '#A9CEE6',
    series: ['#E9C05A', '#82AECB', '#F7674A', '#96BC7E', '#A9CEE6', '#FF9C86', '#F4D98F'],
    fontUI: '"Noto Sans SC","PingFang SC","Hiragino Sans GB","Microsoft YaHei",system-ui,sans-serif',
    fontMono: '"IBM Plex Mono",ui-monospace,Menlo,monospace'
  };

  var reduced =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- 阅读进度条 ---------- */
  function initProgress() {
    var bar = document.querySelector('.progress > i');
    if (!bar) return;
    var ticking = false;
    function paint() {
      var doc = document.documentElement;
      var max = doc.scrollHeight - window.innerHeight;
      var p = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      bar.style.transform = 'scaleX(' + p + ')';
      bar.style.width = '100%';
      bar.style.transformOrigin = 'left center';
      ticking = false;
    }
    window.addEventListener(
      'scroll',
      function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(paint);
        }
      },
      { passive: true }
    );
    window.addEventListener('resize', paint, { passive: true });
    paint();
  }

  /* ---------- 滚动揭示 ---------- */
  function initReveal() {
    var nodes = document.querySelectorAll('.reveal');
    if (!nodes.length) return;
    if (reduced || !('IntersectionObserver' in window)) {
      nodes.forEach(function (n) {
        n.classList.add('is-in');
      });
      return;
    }
    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) {
            e.target.classList.add('is-in');
            io.unobserve(e.target);
          }
        });
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.06 }
    );
    nodes.forEach(function (n) {
      io.observe(n);
    });
    /* 键盘用户 Tab 进尚未入场的区块时立即点亮，保证顺序 Tab 能走遍全文，
       不会出现"从页顶直接跳到页底"。 */
    document.addEventListener('focusin', function (ev) {
      var r = ev.target.closest ? ev.target.closest('.reveal') : null;
      if (r && !r.classList.contains('is-in')) r.classList.add('is-in');
    });
  }

  /* ---------- 返回顶部 ---------- */
  function initToTop() {
    var btn = document.querySelector('.totop');
    if (!btn) return;
    function sync() {
      var on = window.scrollY > 620;
      btn.classList.toggle('is-on', on);
      // 隐藏态（未滚动到出现阈值）时从 Tab 顺序中移除：visibility:hidden 的按钮
      // 仍在 tab order 里，会导致 Tab 到最后停在一个不可见的返回顶部按钮上、
      // 看不到任何高亮。恢复 tabindex 让它在可见时可被键盘到达。
      if (on) {
        btn.setAttribute('tabindex', '0');
      } else {
        btn.setAttribute('tabindex', '-1');
      }
    }
    window.addEventListener('scroll', sync, { passive: true });
    btn.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduced ? 'auto' : 'smooth' });
    });
    sync();
  }

  /* ---------- 术语内联（键盘可用 + 移动端点击） ---------- */
  function initTerms() {
    var terms = document.querySelectorAll('.term');
    if (!terms.length) return;
    function closeAll(except) {
      terms.forEach(function (t) {
        if (t !== except) t.setAttribute('aria-expanded', 'false');
      });
    }
    terms.forEach(function (t) {
      t.setAttribute('aria-expanded', 'false');
      t.addEventListener('click', function (ev) {
        ev.preventDefault();
        var open = t.getAttribute('aria-expanded') === 'true';
        closeAll(t);
        t.setAttribute('aria-expanded', open ? 'false' : 'true');
      });
      t.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') {
          t.setAttribute('aria-expanded', 'false');
        }
      });
    });
    document.addEventListener('click', function (ev) {
      if (!ev.target.closest('.term')) closeAll(null);
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') closeAll(null);
    });
  }

  /* ---------- 顶部仪器栏：窄屏折叠菜单 ---------- */
  function initTopbar() {
    var bar = document.querySelector('.topbar');
    var btn = document.querySelector('.tb-toggle');
    if (!bar || !btn) return;
    function setOpen(on) {
      bar.classList.toggle('is-open', on);
      btn.setAttribute('aria-expanded', on ? 'true' : 'false');
    }
    btn.addEventListener('click', function () {
      setOpen(!bar.classList.contains('is-open'));
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') setOpen(false);
    });
    document.addEventListener('click', function (ev) {
      if (!bar.contains(ev.target)) setOpen(false);
    });
  }

  /* ---------- 页内大纲自动生成（右缘「子午线」刻度尺，扫描 .sec 与 h3.sub） ---------- */
  function buildToc() {
    var box = document.getElementById('toc');
    var main = document.getElementById('main');
    if (!box || !main) return;
    var nodes = main.querySelectorAll('.sec[id], h3.sub[id]');
    if (!nodes.length) {
      box.remove();
      return;
    }
    var html = '<div class="mk-cap">本页</div>';
    nodes.forEach(function (n) {
      var isSub = n.tagName === 'H3';
      var txt = '';
      var no = '';
      if (isSub) {
        txt = n.textContent.replace(/\s+/g, ' ').trim();
      } else {
        var h = n.querySelector('h2');
        if (!h) return;
        var c = h.cloneNode(true);
        var noEl = c.querySelector('.no');
        if (noEl) { no = noEl.textContent.replace(/\s+/g, '').trim(); noEl.remove(); }
        var jp = c.querySelector('.jp');
        if (jp) jp.remove();
        txt = c.textContent.replace(/\s+/g, ' ').trim();
      }
      if (!txt) return;
      html +=
        '<a class="mk' + (isSub ? ' mk--sub' : '') + '" href="#' + n.id + '">' +
        '<i>' + (isSub ? '·' : no || '·') + '</i><span>' + txt.replace(/[<>&]/g, '') + '</span></a>';
    });
    box.innerHTML = html;
  }

  /* ---------- 页内大纲高亮（滚动监听） ---------- */
  function initSpy() {
    var links = Array.prototype.slice.call(
      document.querySelectorAll('#toc a.mk[href^="#"]')
    );
    if (!links.length) return;
    var map = links
      .map(function (a) {
        var id = decodeURIComponent(a.getAttribute('href')).slice(1);
        return { link: a, target: document.getElementById(id) };
      })
      .filter(function (o) {
        return !!o.target;
      });
    if (!map.length) return;
    var ticking = false;

    function topOf(el) {
      /* offsetTop 对 h3.sub 这类嵌套标题可能是“相对 offsetParent”的局部值，
         会导致目录高亮提前落到同一区域里的最后一个小标题。
         用 getBoundingClientRect()+scrollY 统一换算成文档坐标。 */
      var r = el.getBoundingClientRect ? el.getBoundingClientRect() : { top: 0 };
      return r.top + window.scrollY;
    }
    function setActive(current) {
      map.forEach(function (o) {
        o.link.classList.toggle('is-active', o === current);
        if (o === current) o.link.setAttribute('aria-current', 'true');
        else o.link.removeAttribute('aria-current');
      });
    }
    function paint() {
      var marker = window.scrollY + Math.min(220, Math.max(100, window.innerHeight * 0.22));
      var current = map[0];
      map.forEach(function (o) {
        if (topOf(o.target) <= marker) current = o;
      });
      setActive(current);
      ticking = false;
    }
    function schedule() {
      if (!ticking) {
        ticking = true;
        window.requestAnimationFrame(paint);
      }
    }
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule, { passive: true });
    window.addEventListener('load', schedule);
    window.addEventListener('hashchange', function () {
      window.setTimeout(paint, 0);
      window.setTimeout(paint, 80);
    });
    links.forEach(function (a) {
      a.addEventListener('click', function () {
        var id = decodeURIComponent(a.getAttribute('href')).slice(1);
        var hit = map.find(function (o) { return o.target && o.target.id === id; });
        if (hit) setActive(hit);
        window.setTimeout(paint, 80);
        window.setTimeout(paint, 220);
      });
    });
    paint();
  }

  /* ---------- 图表：懒初始化 + 统一 resize ---------- */
  var chartRegistry = [];
  var resizeTimer = null;

  function resizeAll() {
    chartRegistry.forEach(function (c) {
      if (c.inst) c.inst.resize();
    });
  }
  window.addEventListener(
    'resize',
    function () {
      if (resizeTimer) window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(resizeAll, 160);
    },
    { passive: true }
  );

  /**
   * 注册一个图表。
   * @param {string} id  容器元素 id
   * @param {function} build  接收 echarts 实例，调用 setOption
   */
  function ensureECharts() {
    if (echartsState === 'ready' || window.echarts) {
      echartsState = 'ready';
      return Promise.resolve(window.echarts);
    }
    if (echartsState === 'failed') return Promise.reject(new Error('echarts-failed'));
    if (echartsState === 'loading') return libPromises.echarts;
    echartsState = 'loading';
    return loadScript('echarts', CDN_LIBS.echarts, 'echarts', 4500).then(
      function (lib) {
        echartsState = 'ready';
        chartRegistry.forEach(function (c) {
          if (!c.done && c.boot) c.boot();
        });
        return lib;
      },
      function (err) {
        echartsState = 'failed';
        chartRegistry.forEach(function (c) {
          if (!c.done) markVizFailed(c.el, '〔统计图需联网加载 ECharts 后渲染〕');
        });
        throw err;
      }
    );
  }

  CHI.chart = function (id, build) {
    var el = document.getElementById(id);
    if (!el) return;
    var rec = { el: el, build: build, inst: null, done: false };
    chartRegistry.push(rec);

    function boot() {
      if (rec.done) return;
      if (!window.echarts) return; // 库未就绪：保留静态占位内容
      rec.done = true;
      try {
        rec.inst = window.echarts.init(el, null, { renderer: 'svg' });
        rec.build(rec.inst);
        el.classList.add('is-live');
        var viz = el.closest('.viz');
        if (viz) viz.classList.add('is-live');
      } catch (err) {
        rec.done = false;
        if (window.console) console.warn('[CHI] chart ' + id + ' failed:', err);
      }
    }
    rec.boot = boot;
    ensureECharts().catch(function () {
      if (!rec.done) markVizFailed(el, '〔统计图需联网加载 ECharts 后渲染〕');
    });

    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (e) {
            if (e.isIntersecting) {
              boot();
              io.disconnect();
            }
          });
        },
        { rootMargin: '220px 0px' }
      );
      io.observe(el);
    } else {
      boot();
    }
  };

  /** ECharts 通用基础 option，保证全站图表观感一致 */
  CHI.baseOption = function (extra) {
    var T = CHI.THEME;
    var base = {
      backgroundColor: 'transparent',
      color: T.series,
      textStyle: { fontFamily: T.fontUI, color: T.vellumDim, fontSize: 12 },
      tooltip: {
        backgroundColor: '#1B2334',
        borderColor: T.inkLine,
        borderWidth: 1,
        textStyle: { color: T.vellum, fontFamily: T.fontUI, fontSize: 12 },
        extraCssText: 'box-shadow:0 18px 40px -18px rgba(0,0,0,.75);border-radius:4px;'
      },
      grid: { left: 56, right: 26, top: 44, bottom: 48, containLabel: true }
    };
    if (!extra) return base;
    Object.keys(extra).forEach(function (k) {
      base[k] = extra[k];
    });
    return base;
  };

  CHI.axisStyle = function (extra) {
    var T = CHI.THEME;
    var a = {
      axisLine: { lineStyle: { color: T.inkLine } },
      axisTick: { lineStyle: { color: T.inkLine } },
      axisLabel: { color: T.vellumFaint, fontFamily: T.fontUI, fontSize: 11 },
      splitLine: { lineStyle: { color: 'rgba(70,84,111,.65)', type: 'dashed' } },
      nameTextStyle: { color: T.vellumFaint, fontFamily: T.fontUI, fontSize: 11 }
    };
    if (!extra) return a;
    Object.keys(extra).forEach(function (k) {
      a[k] = extra[k];
    });
    return a;
  };

  /* ---------- Mermaid（按需加载 ESM） ---------- */
  function initMermaid() {
    var nodes = Array.prototype.slice.call(document.querySelectorAll('.mermaid'));
    if (!nodes.length) return;
    loadEsm('mermaid', CDN_LIBS.mermaid, 4500)
      .then(function (mod) {
        var mermaid = mod.default || mod;
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'loose',
          theme: 'base',
          // 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）
          layout: 'dagre',
          look: 'classic',
          flowchart: { useMaxWidth: false, minNodeWidth: 0, wrappingWidth: 200 },
          gantt: { useMaxWidth: false },
          sequence: { useMaxWidth: false },
          fontFamily: CHI.THEME.fontUI,
          themeVariables: {
            background: '#1B2334',
            primaryColor: '#2C3750',
            primaryTextColor: '#F1E7CD',
            primaryBorderColor: '#82AECB',
            lineColor: '#9FA194',
            secondaryColor: '#354160',
            tertiaryColor: '#242E42',
            mainBkg: '#2C3750',
            nodeBorder: '#82AECB',
            clusterBkg: 'rgba(44,55,80,.55)',
            clusterBorder: '#46546F',
            edgeLabelBackground: '#242E42',
            titleColor: '#F1E7CD',
            textColor: '#F1E7CD'
          }
        });
        return mermaid.run({ nodes: nodes });
      })
      .catch(function () {
        nodes.forEach(function (n) {
          n.hidden = true;
          markVizFailed(n, '〔流程图需联网加载 Mermaid 后渲染，离线时请阅本节文字说明〕');
        });
      });
  }

  /* ---------- 通用筛选（人物志 / 术语页） ---------- */
  CHI.filter = function (opts) {
    var input = opts.input ? document.getElementById(opts.input) : null;
    var pills = opts.pills
      ? Array.prototype.slice.call(document.querySelectorAll('[data-filter-group="' + opts.pills + '"] .pill'))
      : [];
    var items = Array.prototype.slice.call(document.querySelectorAll(opts.item));
    var stamp = [opts.input || '', opts.pills || '', opts.item || ''].join('|');
    var owner = input || (pills[0] && pills[0].parentNode) || items[0];
    if (owner && owner.getAttribute('data-chi-filter-bound') === stamp) return;
    if (owner) owner.setAttribute('data-chi-filter-bound', stamp);
    var counter = opts.count ? document.getElementById(opts.count) : null;
    var emptyEl = opts.empty ? document.getElementById(opts.empty) : null;
    var active = 'all';

    function apply() {
      var q = input ? input.value.trim().toLowerCase() : '';
      var shown = 0;
      items.forEach(function (el) {
        var hay = (el.getAttribute('data-search') || el.textContent).toLowerCase();
        var cat = el.getAttribute('data-cat') || '';
        var okCat = active === 'all' || cat === active || cat.split(' ').indexOf(active) >= 0;
        var okQ = !q || hay.indexOf(q) >= 0;
        var vis = okCat && okQ;
        el.hidden = !vis;
        if (vis) shown++;
      });
      if (counter) counter.textContent = shown + ' / ' + items.length + ' 项';
      if (emptyEl) emptyEl.hidden = shown !== 0;
    }

    if (input) input.addEventListener('input', apply);
    pills.forEach(function (p) {
      p.addEventListener('click', function () {
        pills.forEach(function (o) {
          o.setAttribute('aria-pressed', String(o === p));
        });
        active = p.getAttribute('data-val') || 'all';
        apply();
      });
    });
    apply();
  };

  /* ---------- 页面自带筛选：避免内联脚本早于 defer 共享脚本执行而失效 ---------- */
  function initAutoFilters() {
    if (document.getElementById('char-q') && document.querySelector('#char-list .card')) {
      CHI.filter({
        input: 'char-q',
        pills: 'char',
        item: '#char-list .card',
        count: 'char-count',
        empty: 'char-empty'
      });
    }
    if (document.getElementById('gl-q') && document.querySelector('#gl-list .card')) {
      CHI.filter({
        input: 'gl-q',
        pills: 'gl',
        item: '#gl-list .card',
        count: 'gl-count',
        empty: 'gl-empty'
      });
    }
  }

  /* ---------- 横向滚动容器的键盘可达性 ---------- */
  function initScrollable() {
    var nodes = document.querySelectorAll('.tblwrap, .svgwrap, .mermaid, .viz');
    nodes.forEach(function (el) {
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.getAttribute('role')) el.setAttribute('role', 'region');
      if (!el.getAttribute('aria-label')) {
        var label = el.classList.contains('mermaid') ? '结构图（可横向滚动）'
          : el.classList.contains('viz') ? '图表（可横向滚动）'
          : el.classList.contains('svgwrap') ? '示意图（可横向滚动）'
          : '表格（可横向滚动）';
        el.setAttribute('aria-label', label);
      }
    });
  }

  /* ---------- 内容块键盘可达：卡片 / 章节区域 / 页首标题 ----------
     Tab 默认只停在交互元素上，静态的卡片、标题、章节会被整块跳过。
     这里把它们补成"带标签的焦点停靠点"：Tab 能逐块停下来，
     读屏会以 region/group + 标签朗读，键盘用户可感知文档结构。 */
  function initBlockFocus() {
    function txt(el) {
      if (!el) return '';
      var c = el.cloneNode(true);
      c.querySelectorAll('.no, .jp').forEach(function (n) { n.remove(); });
      return (c.textContent || '').replace(/\s+/g, ' ').trim();
    }
    function headingTab(el, level) {
      if (!el || !el.textContent.trim()) return;
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      el.setAttribute('role', 'heading');
      el.setAttribute('aria-level', String(level));
      var label = txt(el);
      if (label && !el.getAttribute('aria-label')) el.setAttribute('aria-label', label);
    }
    /* 区块：section 保持有名字的地标 region（供读屏跳转），但停靠点改到 h2 标题，
       避免整个大区块成为 Tab 停靠（过大时会跳到区块中部而非从顶部读起）。 */
    document.querySelectorAll('.sec').forEach(function (sec) {
      var label = txt(sec.querySelector('h2'));
      if (!label) return;
      if (!sec.getAttribute('role')) sec.setAttribute('role', 'region');
      if (!sec.getAttribute('aria-label')) sec.setAttribute('aria-label', label);
      headingTab(sec.querySelector('.fol-head') || sec.querySelector('h2'), 2);
    });
    /* 小标题：带左侧金线的子标题，作为区块内更细的停靠点。 */
    document.querySelectorAll('h3.sub').forEach(function (head) {
      headingTab(head, 3);
    });
    /* 正文/内容块：成段文字（lede）与彩色竖线文本区（kp、margin-note、pullquote）。
       让键盘用户能逐块读入这些文字区块。 */
    document.querySelectorAll('.lede, .kp, .margin-note, .pullquote').forEach(function (el) {
      if (el.closest('a, button, [tabindex]')) return;
      var label = txt(el);
      if (!label) return;
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.getAttribute('role')) el.setAttribute('role', 'group');
      if (!el.getAttribute('aria-label')) el.setAttribute('aria-label', label);
    });
    /* 卡片（非链接）与台账：保持整块可聚焦（有清晰边框，属自足的知识单元）。 */
    document.querySelectorAll('.card').forEach(function (card) {
      // 已是链接的卡片（整卡可点，如全册地图）无需再设停靠点，避免双 tab 停靠
      if (card.tagName === 'A') return;
      var label = txt(card.querySelector('.card__name')) || txt(card.querySelector('h3'));
      if (!label) return;
      if (!card.hasAttribute('tabindex')) card.setAttribute('tabindex', '0');
      if (!card.getAttribute('role')) card.setAttribute('role', 'group');
      if (!card.getAttribute('aria-label')) card.setAttribute('aria-label', label);
    });
    document.querySelectorAll('.ledger').forEach(function (ledger) {
      var label = txt(ledger.querySelector('.ledger__title')) || txt(ledger.querySelector('h3'));
      if (!label) return;
      if (!ledger.hasAttribute('tabindex')) ledger.setAttribute('tabindex', '0');
      if (!ledger.getAttribute('role')) ledger.setAttribute('role', 'group');
      if (!ledger.getAttribute('aria-label')) ledger.setAttribute('aria-label', '三栏台账：' + label);
    });
    /* 页面总标题：只聚焦标题本身，不再让整个 spread（眉标＋题名＋日文＋元信息）成为
       一大块停靠区域——整块聚焦时的外框观感很奇怪。 */
    var spreadTitle = document.querySelector('.spread__title') || document.querySelector('.spread h1');
    headingTab(spreadTitle, 1);
  }

  /* ---------- 4.5 锚点跳转后把键盘焦点交给目标 ---------- */
  function initAnchorFocus() {
    document.addEventListener('click', function (ev) {
      var a = ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
      if (!a) return;
      var id = decodeURIComponent(a.getAttribute('href').slice(1));
      var t = document.getElementById(id);
      if (!t) return;
      // 目标若仍在 .reveal 隐藏态（visibility:hidden）则无法聚焦——先点亮再聚焦
      var rv = t.closest('.reveal');
      if (rv) rv.classList.add('is-in');
      if (!t.hasAttribute('tabindex')) t.setAttribute('tabindex', '-1');
      // preventScroll：默认锚点滚动已发生，避免二次跳动
      try { t.focus({ preventScroll: true }); } catch (e) { t.focus(); }
    });
  }

  /* ---------- 启动 ---------- */
  function boot() {
    initProgress();
    initReveal();
    initToTop();
    initTerms();
    initTopbar();
    buildToc();
    initSpy();
    initMermaid();
    initScrollable();
    initAnchorFocus();
    initBlockFocus();
    initAutoFilters();
    if (chartRegistry.length) ensureECharts().catch(function () {});
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
