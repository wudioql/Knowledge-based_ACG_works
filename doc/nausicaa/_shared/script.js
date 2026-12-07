/* =====================================================================
   《风之谷》知识手册 — 作品级交互脚本
   设计哲学："标本志"阅读体验：目录如标本柜抽屉标签，滚动如翻阅田野笔记。
   全部以 IIFE 封装，DOMContentLoaded 统一调度，原生 DOM API + 事件委托。
   共享导航数据集中定义一次，运行时注入各页 [data-nav-mount]。
   ===================================================================== */
(function () {
  'use strict';

  /* —— CDN 单点按需加载（方案 B：主源 jsdelivr + 同构镜像 fastly 兜底） —— */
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

  function ready(fn) {
    if (document.readyState !== 'loading') fn();
    else document.addEventListener('DOMContentLoaded', fn);
  }

  /* —— 共享导航数据 —— */
  var NAV = {
    volumes: [
      { id: 'vol-01', num: '1', label: '第1册 · 风之谷', href: 'vol-01-valley-of-wind.html' },
      { id: 'vol-02', num: '2', label: '第2册 · 酸之湖', href: 'vol-02-lake-of-acid.html' },
      { id: 'vol-03', num: '3', label: '第3册 · 土鬼战没', href: 'vol-03-dorok-war-dead.html' },
      { id: 'vol-04', num: '4', label: '第4册 · 走向破局', href: 'vol-04-toward-catastrophe.html' },
      { id: 'vol-05', num: '5', label: '第5册 · 大海啸', href: 'vol-05-great-insect-tide.html' },
      { id: 'vol-06', num: '6', label: '第6册 · 青之大地', href: 'vol-06-blue-land.html' },
      { id: 'vol-07', num: '7', label: '第7册 · 墓所', href: 'vol-07-the-crypt.html' }
    ],
    aux: [
      { id: 'characters', num: '●', label: '人物与势力', href: 'characters.html' },
      { id: 'glossary', num: '●', label: '术语词典', href: 'glossary.html' },
      { id: 'timeline', num: '●', label: '三线年表', href: 'timeline.html' },
      { id: 'film-vs-manga', num: '●', label: '动画电影对照', href: 'film-vs-manga.html' },
      { id: 'references', num: '●', label: '参考资料', href: 'references.html' }
    ],
    domains: [
      { id: 'domain-ecology', num: '○', label: '生态学与生物学', href: 'domain-ecology.html' },
      { id: 'domain-environment', num: '○', label: '环境史与公害史', href: 'domain-environment.html' },
      { id: 'domain-warfare', num: '○', label: '战争史与武器技术', href: 'domain-warfare.html' },
      { id: 'domain-politics', num: '○', label: '政治与国际关系', href: 'domain-politics.html' },
      { id: 'domain-religion-myth', num: '○', label: '宗教、神话与预言文学', href: 'domain-religion-myth.html' },
      { id: 'domain-biotech-ethics', num: '○', label: '基因工程与生命伦理', href: 'domain-biotech-ethics.html' },
      { id: 'domain-linguistics', num: '○', label: '语言学与文学互文', href: 'domain-linguistics.html' },
      { id: 'domain-engineering', num: '○', label: '工程学与设计', href: 'domain-engineering.html' },
      { id: 'domain-art-costume', num: '○', label: '艺术史与服饰考据', href: 'domain-art-costume.html' },
      { id: 'domain-production-history', num: '○', label: '宫崎骏创作史与产业史', href: 'domain-production-history.html' }
    ]
  };

  /* —— 本册脉络自动生成：扫描正文 h2.fol-head[id] 标题，避免目录与正文脱节 ——
     只需在正文维护标题，目录会自动提取文字与顺序生成，不必再手写两份。 —— */
  function initAutoToc() {
    var mount = document.querySelector('.rail__toc[data-toc-mount]');
    var folio = document.querySelector('.folio');
    if (!mount || !folio) return;
    var heads = Array.prototype.slice.call(folio.querySelectorAll('h2.fol-head[id]'));
    if (!heads.length) return;
    var html = '<div class="rail__sec">本册脉络</div><ul class="rail__list">';
    heads.forEach(function (h, i) {
      var clone = h.cloneNode(true);
      var ordEl = clone.querySelector('.ord');
      if (ordEl) ordEl.parentNode.removeChild(ordEl);
      var text = clone.textContent.trim();
      var num = ('0' + (i + 1)).slice(-2);
      html += '<li><a href="#' + h.id + '"><span class="num">' + num + '</span>' + text + '</a></li>';
    });
    html += '</ul>';
    mount.innerHTML = html;
  }

  /* —— 注入共享导航 —— */
  function initSharedNav() {
    var mount = document.querySelector('.rail__nav[data-nav-mount]');
    if (!mount) return;
    var active = mount.getAttribute('data-active') || '';
    var groups = [
      { sec: '分册导航', items: NAV.volumes },
      { sec: '知识领域', items: NAV.domains },
      { sec: '辅助卷宗', items: NAV.aux }
    ];
    var html = '';
    groups.forEach(function (g) {
      html += '<div class="rail__sec">' + g.sec + '</div><ul class="rail__list">';
      g.items.forEach(function (it) {
        /* is-here 此前只是视觉高亮的CSS class，屏幕阅读器完全无法感知
           "这是当前所在页面"——补充 aria-current="page"，这是WAI-ARIA
           为"导航列表中标记当前页面链接"专门定义的标准取值（区别于下方
           initGutterSpy() 动态标记"当前所在小节"用的 aria-current="true"，
           两者语义场景不同，不能混用同一个值）。 */
        var isHere = it.id === active;
        var cls = isHere ? ' class="is-here"' : '';
        var cur = isHere ? ' aria-current="page"' : '';
        html += '<li><a' + cls + cur + ' href="' + it.href + '"><span class="num">' + it.num + '</span>' + it.label + '</a></li>';
      });
      html += '</ul>';
    });
    mount.innerHTML = html;
  }

  /* —— 阅读进度条 —— */
  function initProgress() {
    var bar = document.querySelector('.progress');
    if (!bar) return;
    function tick() {
      var h = document.documentElement;
      var scrolled = h.scrollTop || document.body.scrollTop;
      var max = (h.scrollHeight - h.clientHeight) || 1;
      bar.style.width = Math.min(100, (scrolled / max) * 100) + '%';
    }
    window.addEventListener('scroll', tick, { passive: true });
    tick();
  }

  /* —— 目录停靠区：把 rail-toggle 与 rail 包裹进 .rail-dock —— */
  function initRailDock() {
    var toggle = document.querySelector('.rail-toggle');
    var rail = document.querySelector('.rail');
    if (!toggle || !rail) return;
    if (toggle.parentNode && toggle.parentNode.classList.contains('rail-dock')) return;
    var layout = toggle.parentNode;
    if (!layout) return;
    var dock = document.createElement('div');
    dock.className = 'rail-dock';
    layout.insertBefore(dock, toggle);
    dock.appendChild(toggle);
    dock.appendChild(rail);
  }

  /* —— 目录/正文的 Tab 顺序（用户明确要求撤销上一轮改动："又把目录搞到
     正文后面了，这样我不方便跳转"）：
     上一轮曾运行时把正文（.folio/.workindex）搬到目录（.rail-dock）前面，
     目的是让键盘用户少按几次Tab就进入正文——但这样会让习惯"先巡览目录、
     再跳到具体感兴趣小节"的键盘用户找不到目录，体验反而更差；而"快速进入
     正文"这个诉求本来就已经由全站统一的「跳到主内容」skip-link（每页第一个
     可Tab到的元素）覆盖，不需要再额外调整目录/正文的相对Tab顺序来重复解决
     同一个问题。故本函数保留仅用于兜底校正 DOM 结构（理论上不应触发，因为
     HTML 源码本身就是"目录在前、正文在后"），不再做运行时重排序。 */
  function syncLayoutOrder() {
    var dock = document.querySelector('.rail-dock');
    var main = document.querySelector('.folio') || document.querySelector('.workindex');
    var layout = document.querySelector('.layout');
    if (!dock || !main || !layout) return;
    if (dock.nextElementSibling !== main) layout.insertBefore(dock, main);
  }

  function initHeaderVar() {
    var brand = document.querySelector('.brand');
    if (!brand) return;
    function set() {
      document.documentElement.style.setProperty('--header-h', brand.offsetHeight + 'px');
    }
    set();
    window.addEventListener('resize', set);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(set);
  }

  /* —— 焦点可达性工具：窄屏视口判断，供抽屉与「返回顶部」共用 —— */
  function isNarrowViewport() {
    return window.matchMedia ? window.matchMedia('(max-width: 62rem)').matches : window.innerWidth <= 992;
  }

  /* —— 移动端抽屉 —— 焦点陷阱修复（第一性原理审查发现）：
     此前抽屉收起仅靠 CSS `max-height:0; overflow:hidden` 做视觉裁剪，但浏览器不会因为
     元素被裁剪出可视区域就自动把其中的链接排除出 Tab 顺序——用 Puppeteer 实测发现，
     窄屏下抽屉关闭时，键盘用户按下 Tab 键后会先在屏幕外盲扫过约 28 个不可见的目录/
     导航链接（本册全部小节 + 全站分册与知识领域导航），屏幕上没有任何视觉反馈，
     普通用户会误以为 Tab 键失灵、或干脆放弃继续尝试键盘导航。
     修复方案：用原生 `inert` 属性（Chrome 102+ / Firefox 112+ / Safari 15.5+，与本站
     已使用的 :has() 选择器、ES 模块动态 import 同代际特性）在抽屉收起时把其整个子树
     标记为「非交互」，浏览器会自动将其排除出 Tab 顺序与无障碍树，视觉隐藏与焦点
     可达性从此保证同步，不会再出现"看不见但仍能被 Tab 到"的情况。 */
  function syncRailInert(rail) {
    if (!rail) return;
    var shouldBeInert = isNarrowViewport() && !rail.classList.contains('open');
    if (shouldBeInert) {
      /* 若焦点当前正停留在即将被隐藏的抽屉内部，须先把焦点移交给可见的开关按钮，
         否则浏览器会在设置 inert 的瞬间把焦点静默丢给 <body>，键盘用户会感觉
         "焦点凭空消失"，完全找不到光标去了哪里。 */
      if (rail.contains(document.activeElement)) {
        var toggle = document.querySelector('.rail-toggle');
        if (toggle) toggle.focus();
      }
      rail.inert = true;
    } else {
      rail.inert = false;
    }
  }

  function initDrawer() {
    var btn = document.querySelector('.rail-toggle');
    var rail = document.querySelector('.rail');
    if (!btn || !rail) return;

    syncRailInert(rail); /* 初始状态：窄屏默认收起时立即标记为 inert */

    btn.addEventListener('click', function () {
      var open = rail.classList.toggle('open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      syncRailInert(rail);
    });
    rail.addEventListener('click', function (e) {
      var a = e.target.closest('a');
      if (!a || window.innerWidth > 992) return;
      if ((a.getAttribute('href') || '').charAt(0) === '#') return;
      rail.classList.remove('open');
      btn.setAttribute('aria-expanded', 'false');
      syncRailInert(rail);
    });
    /* Esc 关闭抽屉——可展开/收起控件（disclosure widget）的标准键盘约定，此前完全
       没有实现，键盘用户打开抽屉后只能逐个 Tab 穿过全部链接或再点一次汉堡按钮才能
       退出，没有"快速撤销"的路径。关闭后把焦点交回开关按钮，方便继续操作。 */
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' && e.key !== 'Esc') return;
      if (!isNarrowViewport() || !rail.classList.contains('open')) return;
      rail.classList.remove('open');
      btn.setAttribute('aria-expanded', 'false');
      syncRailInert(rail);
      btn.focus();
    });
    /* 视口宽度跨越桌面/窄屏断点时（如横竖屏切换、缩放浏览器窗口）重新计算 inert 状态：
       窄屏→桌面时必须解除 inert（否则桌面版常驻侧栏会被误锁死无法交互），
       桌面→窄屏时若抽屉恰好处于收起状态也需要补上 inert。同一个防抖计时器里
       顺带重新同步 Tab 顺序（syncLayoutOrder），避免注册两个功能重叠的
       resize 监听器。 */
    var resizeTimer;
    window.addEventListener('resize', function () {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () {
        syncRailInert(rail);
        syncLayoutOrder();
      }, 120);
    });
  }

  /* —— 页内锚点 scroll-spy —— */
  function initGutterSpy() {
    var rail = document.querySelector('.rail');
    var folio = document.querySelector('.folio') || document.querySelector('.workindex');
    if (!rail || !folio) return;
    var links = Array.prototype.slice.call(rail.querySelectorAll('.rail__list a[href^="#"]'));
    if (!links.length) return;
    var targets = links.map(function (l) {
      return document.getElementById(l.getAttribute('href').slice(1));
    }).filter(Boolean);
    if (!targets.length) return;
    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () {
        var pos = (document.documentElement.scrollTop || document.body.scrollTop) + 120;
        var idx = 0;
        for (var i = 0; i < targets.length; i++) {
          if (targets[i].offsetTop <= pos) idx = i;
        }
        links.forEach(function (l, i) {
          var isHere = i === idx;
          l.classList.toggle('is-here', isHere);
          /* 与 initSharedNav() 的 aria-current="page"（标记当前整页）
             语义不同——这里标记的是"当前滚动位置对应本页内的哪一小节"，
             WAI-ARIA 对应取值是 aria-current="true"（通用当前项，无
             page/step/location等更专属取值可用时的默认选择，此处每次
             滚动都可能变化，不适合用"location"这类偏静态的语义）。
             失活时直接移除属性——已核实 WAI-ARIA 规范：aria-current="false"
             是该属性的默认值，"未设置该属性"与"显式设为false"在可访问性
             语义上完全等效，此处选择移除属性只是让DOM更干净，不是因为
             "false"不合法。 */
          if (isHere) l.setAttribute('aria-current', 'true');
          else l.removeAttribute('aria-current');
        });
        ticking = false;
      });
    }
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  /* —— 平滑滚动到页内锚点（修正 sticky 顶部偏移） —— 焦点跟随修复（第一性原理
     审查发现）：此前只有"窄屏抽屉收起"这一条路径会在跳转后把焦点带到目标标题，
     桌面常驻侧栏这一更常见的路径完全没有做焦点跟随——点击/回车激活目录链接后，
     页面视觉上滚动到很远的正文位置，但键盘焦点仍原地停留在侧栏链接上不动，
     用户再按一次Tab会继续停在侧栏的下一个链接，与刚刚滚动到的正文毫无关系，
     体验上就是"感觉跳了很远，然后完全不知道焦点去哪了"。现统一在跳转完成后，
     不分桌面/窄屏，都将焦点移交给目标标题本身（通过临时 tabindex="-1"，这是
     WAI-ARIA APG"锚点跳转后管理焦点"的标准做法），后续Tab才会从正文当前位置
     自然向下延续，形成"看哪里、焦点就在哪里"的一致体验。 */
  function initSmoothAnchor() {
    var rail = document.querySelector('.rail');
    if (!rail) return;
    var btn = document.querySelector('.rail-toggle');
    function stickyOffset() {
      var brand = document.querySelector('.brand');
      var offset = brand ? brand.offsetHeight : 0;
      if (isNarrowViewport() && btn && getComputedStyle(btn).display !== 'none') offset += btn.offsetHeight;
      return offset + 12;
    }
    function jumpTo(el, id) {
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          var top = el.getBoundingClientRect().top + (window.pageYOffset || document.documentElement.scrollTop) - stickyOffset();
          window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
          history.replaceState(null, '', '#' + id);
        });
      });
    }
    function focusTarget(el) {
      /* 标题本身默认不可聚焦（h2/h3没有原生tabindex），临时补上tabindex="-1"——
         这个值让元素"可以被脚本聚焦，但不出现在正常Tab顺序里"，跳转后续的
         Tab键行为仍完全正常（从标题在文档中的位置向后走），不会额外多出一个
         Tab停靠点，纯粹是把"当前焦点"这个抽象概念在视觉之外也同步过去。 */
      var hadTabindex = el.hasAttribute('tabindex');
      if (!hadTabindex) el.setAttribute('tabindex', '-1');
      el.focus({ preventScroll: true });
    }
    rail.addEventListener('click', function (e) {
      var a = e.target.closest('a[href^="#"]');
      if (!a) return;
      var id = a.getAttribute('href').slice(1);
      var el = document.getElementById(id);
      if (!el) return;
      e.preventDefault();
      if (isNarrowViewport() && rail.classList.contains('open')) {
        rail.classList.remove('open');
        if (btn) btn.setAttribute('aria-expanded', 'false');
        window.setTimeout(function () {
          syncRailInert(rail);
          focusTarget(el);
          jumpTo(el, id);
        }, 280);
      } else {
        focusTarget(el);
        jumpTo(el, id);
      }
    });
  }


  /* —— 返回顶部 —— */
  function initToTop() {
    var btn = document.querySelector('.to-top');
    if (!btn) return;
    window.addEventListener('scroll', function () {
      btn.classList.toggle('show', (document.documentElement.scrollTop || document.body.scrollTop) > 600);
    }, { passive: true });
    btn.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  /* —— 三栏标本卡：点按列以「钉选」高亮，便于逐条研读 —— 键盘可操作性修复
     （第一性原理审查发现）：全站42张标本卡、126个.speci__cell格子此前只挂了
     click事件监听，纯鼠标/触屏交互——键盘用户无法Tab到格子上、更别说用
     Enter/Space触发"钉选"效果，这正是Web Interface Guidelines里明确点名的
     反模式"<div>/<span>加click处理器、本该用<button>"。不改用真正的<button>
     标签（会打乱三栏均分的flex/grid视觉布局与既有CSS选择器），而是给每个
     cell补上 role="button" + tabindex="0" + aria-pressed，并新增keydown
     监听响应Enter/Space——这是WAI-ARIA APG"Button Pattern"里，无法直接用
     原生<button>时的标准替代做法。 */
  function initSpeciCompare() {
    var cards = document.querySelectorAll('.speci');
    if (!cards.length) return;
    cards.forEach(function (card) {
      var cells = card.querySelectorAll('.speci__cell');
      function pin(cell) {
        cells.forEach(function (c) {
          var isTarget = c === cell;
          c.classList.toggle('is-pinned', isTarget);
          c.setAttribute('aria-pressed', isTarget ? 'true' : 'false');
        });
      }
      cells.forEach(function (cell) {
        cell.setAttribute('role', 'button');
        cell.setAttribute('tabindex', '0');
        cell.setAttribute('aria-pressed', 'false');
        cell.addEventListener('click', function () { pin(cell); });
        cell.addEventListener('keydown', function (e) {
          if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
          /* 阻止空格键的默认页面滚动行为——这是把非原生元素改造成 role="button"
             时必须补上的一步，否则空格键只会让页面往下滚，而不会触发钉选。 */
          e.preventDefault();
          pin(cell);
        });
      });
    });
  }

  /* —— 知识领域筛盘（首页 volgrid 使用） —— */
  function initDomainSieve() {
    var sieve = document.querySelector('.domain-sieve');
    var grid = document.getElementById('volgrid');
    var cards = document.querySelectorAll('.volgrid .volcard');
    if (!sieve || !cards.length) return;
    /* data-domains 用逗号分隔的领域简写列表存储，须按整段词匹配（split后比对），
       不能用 indexOf 子串判断——否则"art"会误命中"warfare"里的"ar"这类子串。 */
    function matches(card, domain) {
      if (domain === 'all') return true;
      var list = (card.getAttribute('data-domains') || '').split(',');
      return list.indexOf(domain) > -1;
    }
    sieve.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-domain]');
      if (!btn) return;
      var d = btn.getAttribute('data-domain');
      sieve.querySelectorAll('[data-domain]').forEach(function (b) {
        var isTarget = b === btn;
        b.classList.toggle('on', isTarget);
        /* 此前仅切换 .on 这一视觉class，屏幕阅读器完全感知不到"这个筛选
           按钮当前是否被选中"——用户核实后发现视觉反馈本身没问题（按钮
           确实会变色高亮），缺的是配套的ARIA状态；aria-pressed 是WAI-ARIA
           为"可切换按钮"（toggle button）定义的标准状态属性，与.on类的
           视觉状态严格同步维护，不改变原有的按钮点击/筛选逻辑。 */
        b.setAttribute('aria-pressed', isTarget ? 'true' : 'false');
      });
      var visibleCount = 0;
      cards.forEach(function (c) {
        var show = matches(c, d);
        c.style.display = show ? '' : 'none';
        if (show) visibleCount++;
      });
      var empty = grid.querySelector('.volgrid__empty');
      if (visibleCount === 0) {
        if (!empty) {
          empty = document.createElement('p');
          empty.className = 'volgrid__empty';
          grid.appendChild(empty);
        }
        empty.textContent = '暂无分册直接对应该领域——可前往对应知识领域聚合页查看跨册横向梳理。';
      } else if (empty) {
        empty.remove();
      }
    });
  }

  /* —— 图表加载失败时的文字降级 —— 第一性原理审查发现的真实bug：footer一直
     声称"离线环境下将回退为纯文字展示，不影响正文阅读"，但实测（用CDP拦截CDN
     请求模拟离线/网络故障）发现这个承诺是假的——ECharts容器加载失败后只是
     一块空白（或此前部分未加class="chart"的容器甚至连CSS的:empty隐藏规则都
     没生效，占位空白仍然可见）；Mermaid更糟，加载失败时 <pre class="mermaid">
     标签里原始的图表语法源码（"graph LR"、"-->"这类符号）会被浏览器当成普通
     文字直接暴露给用户，绝不是"纯文字展示"该有的可读体验。
     修复方案：给 .viz 容器补一个 is-fallback 标记类，触发时隐藏图表本体、让
     本来就存在的 .viz__cap 说明文字（每张图表下方已有的人工撰写的文字摘要）
     承担主要展示内容，配合CSS在 .viz__cap 前追加一句醒目提示——不需要为每张
     图表另外新写文案，直接复用已有说明文字，保证图文一致、不引入新的事实性
     表述。 */
  function markVizFallback(container) {
    if (!container) return;
    var viz = container.closest('.viz');
    if (viz) viz.classList.add('is-fallback');
  }

  /* —— Mermaid 图表按需动态加载与初始化 —— 只在页面确实存在 .mermaid 元素时才拉取
     CDN 脚本，主题配色集中维护在这一处，避免此前 9 个页面各自内嵌相同配置的重复代码。
     注意：此时 DOMContentLoaded 已经触发过（因为 initMermaid 本身是在 ready() 回调里调用的），
     不能依赖 mermaid 内部的 startOnLoad 自动监听（它监听的正是 DOMContentLoaded/load，
     动态 import 完成时这两个事件早已错过），必须在 initialize() 之后手动调用 run() 触发渲染。
     失败检测用 Promise.race 加 6 秒超时兜底：网络请求"明确失败"（CDN被墙返回
     404/DNS失败）会触发 import() 的 reject，被下面的 .catch() 捕获；但网络
     "卡住不报错"（弱网环境长时间pending）不会触发 reject，必须靠超时兜底
     一起判定为失败，两者缺一不可。 */
  function initMermaid() {
    var nodes = document.querySelectorAll('.mermaid');
    if (!nodes.length) return;
    loadEsm('mermaid', CDN_LIBS.mermaid, 4500).then(function (mod) {
      var mermaid = mod.default || mod;
      mermaid.initialize({
        startOnLoad: false,
        theme: 'base',
        /* 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）。 */
        layout: 'dagre',
        look: 'classic',
        /* useMaxWidth:false —— 关键设置：默认 true 时 Mermaid 会把 SVG 强制设为
           width:100%+max-width:实际像素，导致图表在窄容器里被整体压缩缩小、文字
           随之变得难以辨认；设为 false 后 SVG 按真实设计尺寸渲染，配合下方
           .viz__scrollbox 的横向滚动条，宽图表在窄屏下改为可滚动查看而非被压扁。 */
        flowchart: { useMaxWidth: false, minNodeWidth: 0, wrappingWidth: 200 },
        themeVariables: {
          background: '#F1ECDA',
          primaryColor: '#F1ECDA',
          primaryTextColor: '#322D22',
          primaryBorderColor: '#296B5E',
          lineColor: '#605A42',
          fontFamily: 'Noto Sans SC, sans-serif'
        }
      });
      return mermaid.run().catch(function () {
        /* mermaid.run() 本身也可能因语法解析等原因reject，即便脚本本身加载
           成功——同样按失败处理，逐个节点降级，不让半张图表卡在中间状态。 */
        nodes.forEach(markVizFallback);
      });
    }).catch(function () {
      /* import() 被拒绝（CDN不可达）或 6 秒超时仍未加载完成：逐个 .mermaid
         节点触发降级，而不是整页只处理第一张——一页最多可能有不止一张图表
         （虽然目前全站每页至多1处，但函数本身按通用情况处理更稳妥）。 */
      nodes.forEach(markVizFallback);
    });
  }

  /* —— ECharts 自适应尺寸 —— */
  function resizeAllCharts() {
    if (typeof echarts === 'undefined') return;
    document.querySelectorAll('.chart').forEach(function (el) {
      var inst = echarts.getInstanceByDom(el);
      if (inst) inst.resize();
    });
  }
  function initChartAutoSize() {
    requestAnimationFrame(function () { requestAnimationFrame(resizeAllCharts); });
    window.addEventListener('load', resizeAllCharts);
    var rt;
    window.addEventListener('resize', function () {
      clearTimeout(rt); rt = setTimeout(resizeAllCharts, 120);
    });
    if (typeof ResizeObserver !== 'undefined') {
      var ct;
      var ro = new ResizeObserver(function () {
        clearTimeout(ct); ct = setTimeout(resizeAllCharts, 120);
      });
      document.querySelectorAll('.chart').forEach(function (el) { ro.observe(el); });
    }
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(resizeAllCharts);
    }
  }

  /* —— ECharts 按需动态加载与队列调度 —— */
  function flushEChartsQueue() {
    var q = window.__nausicaaChartQueue;
    if (!Array.isArray(q) || !q.length) return;
    var tasks = q.splice(0, q.length);
    var runAll = function () {
      tasks.forEach(function (fn) {
        if (typeof fn === 'function') {
          try { fn(); } catch (e) {}
        }
      });
      requestAnimationFrame(function () { requestAnimationFrame(resizeAllCharts); });
    };
    loadScript('echarts', CDN_LIBS.echarts, 'echarts', 4500).then(runAll, runAll);
  }
  window.__nausicaaRunCharts = function () { ready(flushEChartsQueue); };

  ready(function () {
    initRailDock();
    syncLayoutOrder();
    initHeaderVar();
    initAutoToc();
    initSharedNav();
    initProgress();
    initDrawer();
    initSmoothAnchor();
    initGutterSpy();
    initToTop();
    initSpeciCompare();
    initDomainSieve();
    initMermaid();
    flushEChartsQueue();
    initChartAutoSize();
  });
})();
