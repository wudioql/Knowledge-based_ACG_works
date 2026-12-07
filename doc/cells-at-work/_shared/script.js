(function(){
  'use strict';
  function $(sel, root){ return (root || document).querySelector(sel); }
  function $all(sel, root){ return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  /* CDN 单点按需加载（方案 B：主源 jsdelivr + 同构镜像 fastly 兜底） */
  var CDN_LIBS = {
    echarts: [
      'https://cdn.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js',
      'https://fastly.jsdelivr.net/npm/echarts@6.1.0/dist/echarts.min.js'
    ],
    svgjs: [
      'https://cdn.jsdelivr.net/npm/@svgdotjs/svg.js@3.2.8/dist/svg.min.js',
      'https://fastly.jsdelivr.net/npm/@svgdotjs/svg.js@3.2.8/dist/svg.min.js'
    ],
    mermaid: [
      'https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs',
      'https://fastly.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs'
    ]
  };
  var libPromises = Object.create(null);

  function withTimeout(promise, ms){
    return Promise.race([
      promise,
      new Promise(function(_, reject){
        setTimeout(function(){ reject(new Error('cdn-timeout')); }, ms || 4500);
      })
    ]);
  }

  function loadScript(key, urls, globalName, ms){
    if(globalName && window[globalName]) return Promise.resolve(window[globalName]);
    if(libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function(chain, url){
      return chain.catch(function(){
        return withTimeout(new Promise(function(resolve, reject){
          var s = document.createElement('script');
          s.src = url;
          s.async = true;
          s.onload = function(){
            if(!globalName || window[globalName]) resolve(globalName ? window[globalName] : true);
            else reject(new Error(key + '-missing-global'));
          };
          s.onerror = function(){ reject(new Error(key + '-load-error')); };
          document.head.appendChild(s);
        }), ms || 4500);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  function loadEsm(key, urls, ms){
    if(libPromises[key]) return libPromises[key];
    libPromises[key] = urls.reduce(function(chain, url){
      return chain.catch(function(){
        return withTimeout(import(url), ms || 4500);
      });
    }, Promise.reject(new Error('init')));
    return libPromises[key];
  }

  /* 各分卷 / 外传 Mermaid 配色：[primaryColor, primaryBorderColor, lineColor] */
  var MERMAID_DEFAULT = ['#E8FFFB', '#14B8A6', '#59706E'];
  var MERMAID_EXACT = {
    'black-vol-01.html': ['#FEE2E2', '#EF4444', '#7F1D1D'],
    'black-vol-02.html': ['#FFE4E6', '#EF4444', '#7F1D1D'],
    'black-vol-03.html': ['#E0F2FE', '#0284C7', '#0369A1'],
    'black-vol-04.html': ['#FFE4E6', '#D97706', '#92400E'],
    'black-vol-05.html': ['#FEE2E2', '#EF4444', '#7F1D1D'],
    'black-vol-06.html': ['#E0F2FE', '#0284C7', '#0369A1'],
    'black-vol-07.html': ['#F3E8FF', '#7C3AED', '#5B21B6'],
    'black-vol-08.html': ['#FEE2E2', '#EF4444', '#7F1D1D'],
    'spin-off-bacteria-neo.html': ['#F7FEE7', '#84CC16', '#4D7C0F'],
    'spin-off-cat.html': ['#FFFBEB', '#F59E0B', '#B45309'],
    'spin-off-friends.html': ['#EFF6FF', '#3B82F6', '#1E3A8A'],
    'spin-off-medicine.html': ['#EEF2FF', '#6366F1', '#4338CA'],
    'spin-off-muscle.html': ['#FEF2F2', '#EF4444', '#991B1B'],
    'spin-off-not-at-work.html': ['#FFF7ED', '#F97316', '#C2410C']
  };
  var MERMAID_PREFIXES = [
    ['lady-', ['#FFE4E6', '#EC4899', '#BE185D']],
    ['baby-', ['#ECFDF5', '#10B981', '#047857']],
    ['bacteria-', ['#F7FEE7', '#84CC16', '#4D7C0F']],
    ['illegal-', ['#FFF1F2', '#E11D48', '#881337']],
    ['platelets-', ['#FFFBEB', '#F59E0B', '#D97706']],
    ['white-', ['#F8FAFC', '#64748B', '#475569']]
  ];

  function getCurrentPage(){
    var page = document.body.getAttribute('data-page') || '';
    if(!page){
      var segments = window.location.pathname.split('/');
      page = segments[segments.length - 1] || 'index.html';
    }
    return page || 'index.html';
  }

  function getMermaidPalette(page){
    if(MERMAID_EXACT[page]) return MERMAID_EXACT[page];
    for(var i = 0; i < MERMAID_PREFIXES.length; i++){
      if(page.indexOf(MERMAID_PREFIXES[i][0]) === 0) return MERMAID_PREFIXES[i][1];
    }
    return MERMAID_DEFAULT;
  }

  var navGroups = [
    {
      title: "主线原作 (6卷完结)",
      links: [
        { path: "vol-01-basic-defense.html", label: "第1卷：屏障入侵" },
        { path: "vol-02-crisis-lineage.html", label: "第2卷：造血危机" },
        { path: "vol-03-adaptive-immunity.html", label: "第3卷：获得免疫" },
        { path: "vol-04-barrier-circulation.html", label: "第4卷：大出血休克" },
        { path: "vol-05-microbiome-cancer.html", label: "第5卷 : 肠群癌变" },
        { path: "vol-06-modern-medicine.html", label: "第6卷：现代医学" },
        { path: "specials.html", label: "特别篇：干癣/感冒" }
      ]
    },
    {
      title: "核心外传·BLACK (8卷完结)",
      links: [
        { path: "black-vol-01.html", label: "BLACK 第1卷：抽烟缺氧" },
        { path: "black-vol-02.html", label: "BLACK 第2卷：足癣心梗" },
        { path: "black-vol-03.html", label: "BLACK 第3卷：失血休克" },
        { path: "black-vol-04.html", label: "BLACK 第4卷：糖尿病痔" },
        { path: "black-vol-05.html", label: "BLACK 第5卷：胰腺坏疽" },
        { path: "black-vol-06.html", label: "BLACK 第6卷：洗胃抑郁" },
        { path: "black-vol-07.html", label: "BLACK 第7卷：癌症化疗" },
        { path: "black-vol-08.html", label: "BLACK 第8卷：终极稳态" }
      ]
    },
    {
      title: "核心外传·BABY (4卷完结)",
      links: [
        { path: "baby-vol-01.html", label: "BABY 第1卷：母胎羊水" },
        { path: "baby-vol-02.html", label: "BABY 第2卷：黄疸疫苗" },
        { path: "baby-vol-03.html", label: "BABY 第3卷：过敏窒息" },
        { path: "baby-vol-04.html", label: "BABY 第4卷：流感抗体" }
      ]
    },
    {
      title: "核心外传·LADY (5卷完结)",
      links: [
        { path: "lady-vol-01.html", label: "LADY 第1卷：痛经贫血" },
        { path: "lady-vol-02.html", label: "LADY 第2卷：雌雄激素" },
        { path: "lady-vol-03.html", label: "LADY 第3卷：妊娠免疫" },
        { path: "lady-vol-04.html", label: "LADY 第4卷：分娩乳汁" },
        { path: "lady-vol-05.html", label: "LADY 第5卷：更年稳态" }
      ]
    },
    {
      title: "常驻菌群系列 (工作细菌)",
      links: [
        { path: "bacteria-vol-01-04.html", label: "工作细菌 1-4卷" },
        { path: "bacteria-vol-05-07.html", label: "工作细菌 5-7卷" },
        { path: "spin-off-bacteria-neo.html", label: "工作细菌Neo" }
      ]
    },
    {
      title: "人气外传 (血液/特种)",
      links: [
        { path: "platelets-vol-01-02.html", label: "血小板 1-2卷" },
        { path: "platelets-vol-03-04.html", label: "血小板 3-4卷" },
        { path: "white-vol-01-02.html", label: "WHITE 1-2卷" },
        { path: "white-vol-03-04.html", label: "WHITE 3-4卷" },
        { path: "illegal-vol-01-02.html", label: "ILLEGAL 1-2卷" },
        { path: "illegal-vol-03-04.html", label: "ILLEGAL 3-4卷" }
      ]
    },
    {
      title: "轻量科普外传系列",
      links: [
        { path: "spin-off-not-at-work.html", label: "不工作细胞 (5卷)" },
        { path: "spin-off-friends.html", label: "想交朋友 (6卷)" },
        { path: "spin-off-cat.html", label: "工作细胞 猫 (5卷)" },
        { path: "spin-off-muscle.html", label: "工作细胞Muscle (5卷)" },
        { path: "spin-off-medicine.html", label: "工作细胞 药 (4卷)" }
      ]
    },
    {
      title: "官方参考与实用工具",
      links: [
        { path: "guidebooks.html", label: "官方参考书库" },
        { path: "glossary.html", label: "专业术语表" },
        { path: "references.html", label: "文献参考自检" }
      ]
    }
  ];

  function initHeaderHeight(){
    var header = $('.labbar');
    if (header) {
      var h = header.getBoundingClientRect().height;
      document.documentElement.style.setProperty('--header-height', h + 'px');
    }
  }

  function initDynamicNavigation() {
    var page = document.body.getAttribute('data-page') || '';
    if (!page) {
      var segments = window.location.pathname.split('/');
      page = segments[segments.length - 1] || 'index.html';
    }
    if (page === '') page = 'index.html';

    var flatLinks = [];
    navGroups.forEach(function(group) {
      group.links.forEach(function(link) {
        flatLinks.push(link);
      });
    });

    var currentIndex = -1;
    for (var i = 0; i < flatLinks.length; i++) {
      if (flatLinks[i].path === page) {
        currentIndex = i;
        break;
      }
    }

    // 1. Rebuild #lablinks (Top Nav)
    var topLinks = [
      { path: "index.html", label: "总览", activeKey: "index" },
      { path: "vol-01-basic-defense.html", label: "原作漫画", activeKey: "vol-|specials" },
      { path: "black-vol-01.html", label: "核心外传", activeKey: "black-|baby-|lady-" },
      { path: "bacteria-vol-01-04.html", label: "扩展外传", activeKey: "bacteria-|spin-off-|platelets-|white-|illegal-" },
      { path: "guidebooks.html", label: "官方书库", activeKey: "guidebooks" },
      { path: "glossary.html", label: "术语表", activeKey: "glossary" },
      { path: "references.html", label: "参考自检", activeKey: "references" }
    ];

    var topNavHTML = '';
    topLinks.forEach(function(link) {
      var isActive = false;
      var keys = link.activeKey.split('|');
      for (var k = 0; k < keys.length; k++) {
        var key = keys[k];
        if (key === 'index') {
          if (page === 'index.html') isActive = true;
        } else {
          if (page.indexOf(key) === 0) isActive = true;
        }
      }
      var activeClass = isActive ? ' class="active"' : '';
      topNavHTML += '<a' + activeClass + ' href="' + link.path + '">' + link.label + '</a>\n';
    });

    var lablinks = $('#lablinks') || $('.lablinks');
    if (lablinks) {
      lablinks.innerHTML = topNavHTML;
    }

    // 2. Rebuild .slide-rail (Sidebar) wrapping with .slide-rail-inner for robust sticky grid
    var sidebar = $('.slide-rail');
    if (sidebar) {
      var sidebarHTML = '<div class="slide-rail-inner">\n<div class="rail-card rail-card-title"><span class="rail-kicker">Specimen Index</span><strong>手册切片</strong></div>\n';
      
      navGroups.forEach(function(group) {
        // Check if group contains current active page
        var hasActivePage = false;
        group.links.forEach(function(link) {
          if (link.path === page) {
            hasActivePage = true;
          }
        });

        // Add class to collapse non-active groups (if on index.html, all groups will collapse!)
        var groupClass = hasActivePage ? 'rail-group' : 'rail-group is-collapsed';
        
        sidebarHTML += '<div class="' + groupClass + '">\n<h2>' + group.title + '</h2>\n';
        group.links.forEach(function(link) {
          var isCurrent = (link.path === page);
          var activeClass = isCurrent ? 'rail-link is-current' : 'rail-link';
          sidebarHTML += '<a class="' + activeClass + '" href="' + link.path + '"><span>' + link.label + '</span></a>\n';
        });
        sidebarHTML += '</div>\n';
      });
      sidebarHTML += '</div>\n'; // Close slide-rail-inner
      sidebar.innerHTML = sidebarHTML;

      // Bind manual expansion/collapse click event to h2 elements
      var headers = $all('.rail-group h2', sidebar);
      headers.forEach(function(h2) {
        h2.addEventListener('click', function() {
          var group = h2.parentNode;
          group.classList.toggle('is-collapsed');
        });
      });
    }

    // 3. Rebuild .page-turner (Bottom Navigation)
    var turners = $all('.page-turner');
    if (turners.length > 0 && currentIndex !== -1) {
      var prevLink = flatLinks[currentIndex - 1];
      var nextLink = flatLinks[currentIndex + 1];

      turners.forEach(function(turner) {
        var turnerHTML = '';
        if (prevLink) {
          turnerHTML += '<a href="' + prevLink.path + '">← 上一页：' + prevLink.label + '</a>\n';
        } else {
          turnerHTML += '<a href="index.html" class="disabled" style="opacity: 0.5; pointer-events: none;">已是第一页</a>\n';
        }

        turnerHTML += '<a href="index.html">回到手册总览</a>\n';

        if (nextLink) {
          turnerHTML += '<a href="' + nextLink.path + '">下一页：' + nextLink.label + ' →</a>\n';
        } else {
          turnerHTML += '<a href="index.html" class="disabled" style="opacity: 0.5; pointer-events: none;">已是最后一页</a>\n';
        }
        turner.innerHTML = turnerHTML;
      });
    }
  }

  function initMenus(){
    var btn = $('.bench-toggle'); var nav = $('#lablinks'); var rail = $('.slide-rail');
    if(!btn || !nav) return;
    btn.addEventListener('click', function(){
      var open = btn.getAttribute('aria-expanded') === 'true';
      btn.setAttribute('aria-expanded', String(!open));
      nav.classList.toggle('is-open', !open);
      if(rail) rail.classList.toggle('is-open', !open);

      // 在触控栏展开折叠后，延迟 50 毫秒等待 DOM 重绘并重新测量、校准顶栏实际高度
      setTimeout(initHeaderHeight, 50);
    });
  }

  function initPageOutline(){
    var main = $('.workbench');
    if(!main || document.querySelector('.page-outline')) return;
    var selectors = [
      '.workbench h2',
      '.workbench .chapter-card h3',
      '.workbench .series-panel h3',
      '.workbench .special-card h3',
      '.workbench .guide-card h3',
      '.workbench .glossary-block h3'
    ].join(',');
    var seen = {};
    var items = [];
    function cleanLabel(el){
      var clone = el.cloneNode(true);
      $all('small', clone).forEach(function(s){ s.remove(); });
      return clone.textContent.replace(/\s+/g,' ').trim();
    }
    function getTarget(el, index){
      var holder = el.closest('article[id], section[id]');
      if(holder && holder.id) return holder;
      if(!el.id) el.id = 'outline-' + (document.body.getAttribute('data-page') || 'page').replace(/[^a-z0-9]+/gi,'-') + '-' + index;
      return el;
    }
    $all(selectors, main).forEach(function(el, index){
      if(el.closest('.page-outline')) return;
      var label = cleanLabel(el);
      if(!label || label.length < 2) return;
      var target = getTarget(el, index + 1);
      if(seen[target.id]) return;
      seen[target.id] = true;

      // 自适应标本标签注入：直接调用卡片现有的 sample-stamp，展示章节或卷别话数
      var card = el.closest('.chapter-card');
      if (card) {
        var stampEl = $('.sample-stamp', card);
        if (stampEl) {
          var stampStr = stampEl.textContent.trim();
          if (stampStr) {
            // 去除 Sample 前缀使大纲更为精炼紧凑
            stampStr = stampStr.replace(/^Sample\s+/i, '');
            // 采用极简中点“ · ”替代突兀的中括号，让整体阅读更富高级感、简洁大方
            label = stampStr + ' · ' + label;
          }
        }
      }

      items.push({ id: target.id, label: label, level: el.tagName.toLowerCase() === 'h3' ? 3 : 2 });
    });
    if(items.length < 2) return;
    var aside = document.createElement('aside');
    aside.className = 'page-outline';
    aside.setAttribute('aria-label','本页大纲目录');
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'outline-toggle';
    btn.setAttribute('aria-expanded','false');
    btn.innerHTML = '<span aria-hidden="true">☰</span><b>本页大纲</b><em class="outline-count" aria-hidden="true">' + items.length + '</em>';
    var panel = document.createElement('nav');
    panel.className = 'outline-panel';
    panel.setAttribute('aria-label','本页目录');
    var title = document.createElement('div');
    title.className = 'outline-title';
    title.textContent = '本页目录';
    panel.appendChild(title);
    items.forEach(function(item){
      var a = document.createElement('a');
      a.href = '#' + item.id;
      a.className = 'outline-link level-' + item.level;
      a.textContent = item.label;
      a.addEventListener('click', function(){
        aside.classList.remove('is-open');
        btn.setAttribute('aria-expanded','false');
      });
      panel.appendChild(a);
    });
    aside.appendChild(btn);
    aside.appendChild(panel);
    aside.classList.add('is-attention');
    document.body.appendChild(aside);
    var attentionTimer = window.setTimeout(function(){ aside.classList.remove('is-attention'); }, 6500);
    btn.addEventListener('click', function(){
      window.clearTimeout(attentionTimer);
      aside.classList.remove('is-attention');
      var open = aside.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('keydown', function(e){
      if(e.key === 'Escape'){
        aside.classList.remove('is-open');
        btn.setAttribute('aria-expanded','false');
      }
    });
    if('IntersectionObserver' in window){
      var links = {};
      $all('.outline-link', panel).forEach(function(a){ links[a.getAttribute('href').slice(1)] = a; });
      var observer = new IntersectionObserver(function(entries){
        entries.forEach(function(entry){
          if(entry.isIntersecting){
            $all('.outline-link.is-active', panel).forEach(function(a){ a.classList.remove('is-active'); });
            var active = links[entry.target.id];
            if(active) active.classList.add('is-active');
          }
        });
      }, { rootMargin: '-18% 0px -68% 0px', threshold: 0.01 });
      items.forEach(function(item){
        var target = document.getElementById(item.id);
        if(target) observer.observe(target);
      });
    }
  }

  function initProgressBar(){
    if (document.getElementById('flow-progress')) return;
    var bar = document.createElement('div');
    bar.id = 'flow-progress';
    bar.className = 'flow-progress';
    bar.setAttribute('aria-hidden', 'true');
    document.body.appendChild(bar);
    var ticking = false;
    function update(){
      var doc = document.documentElement;
      var max = Math.max(1, doc.scrollHeight - window.innerHeight);
      var ratio = Math.min(1, Math.max(0, window.scrollY / max));
      bar.style.transform = 'scaleX(' + ratio.toFixed(4) + ')';
      ticking = false;
    }
    function requestUpdate(){
      if(!ticking){
        window.requestAnimationFrame(update);
        ticking = true;
      }
    }
    update();
    window.addEventListener('scroll', requestUpdate, { passive: true });
    window.addEventListener('resize', requestUpdate);
  }

  function initChapterSearch(){
    $all('.chapter-search').forEach(function(input){
      input.addEventListener('input', function(){
        var q = input.value.trim().toLowerCase();
        $all('.chapter-card').forEach(function(card){
          var txt = (card.textContent + ' ' + (card.dataset.keywords || '')).toLowerCase();
          card.classList.toggle('is-hidden', q && txt.indexOf(q) === -1);
        });
      });
    });
  }

  function initGlossarySearch(){
    var input = $('#glossarySearch'); if(!input) return;
    input.addEventListener('input', function(){
      var q = input.value.trim().toLowerCase();
      $all('.glossary-block').forEach(function(block){
        block.classList.toggle('is-hidden', q && block.textContent.toLowerCase().indexOf(q) === -1);
      });
    });
  }

  function initChart(){
    var el = $('#domainChart'); if(!el) return;
    function showFallback(){
      el.classList.add('is-fallback');
      el.innerHTML = '<p>领域分布：免疫学（18）、微生物/病毒（19）、血液循环（10）、皮肤屏障（7）、肿瘤与药物（12）、公共卫生（11）、发育/物种（9）。</p>';
    }
    loadScript('echarts', CDN_LIBS.echarts, 'echarts', 4500)
      .then(function(echarts){
        var chart = echarts.init(el);
        chart.setOption({
          color:['#A81D4D','#D63B6D','#D98A00','#1D5BBF','#0F766E','#6D28D9','#4D7C0F'],
          tooltip:{trigger:'item'},
          radar:{indicator:[
            {name:'免疫学',max:20},{name:'微生物/病毒',max:20},{name:'血液循环',max:14},{name:'皮肤屏障',max:10},{name:'肿瘤/药物',max:14},{name:'公共卫生',max:14},{name:'发育/物种',max:12}
          ],radius:'62%',axisName:{color:'#24181C'}},
          series:[{type:'radar',areaStyle:{opacity:.18},data:[{name:'知识覆盖',value:[18,19,10,7,12,11,9]}]}]
        });
        window.addEventListener('resize', function(){ chart.resize(); });
      })
      .catch(showFallback);
  }

  function initSvg(){
    var el = $('#cellSvg'); if(!el) return;
    loadScript('svgjs', CDN_LIBS.svgjs, 'SVG', 4500)
      .then(function(SVG){
        el.innerHTML = '';
        var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        var draw = SVG().addTo(el).viewbox(0,0,360,280).size('100%','100%');
        draw.rect(360,280).radius(28).fill('#FEF7F9');
        draw.circle(242).center(180,126).fill('none').stroke({color:'#A81D4D',width:10,opacity:.14});
        var scope = draw.circle(224).center(180,126).fill('#FCEBF0').stroke({color:'#A81D4D',width:3});
        var clip = draw.clip().add(draw.circle(224).center(180,126));
        var g = draw.group().clipWith(clip);
        g.path('M35 158 C92 82 150 209 233 121 C278 75 318 109 350 76').fill('none').stroke({color:'#EDA6BC',width:34,opacity:.72});
        g.path('M36 158 C92 82 150 209 233 121 C278 75 318 109 350 76').fill('none').stroke({color:'#A81D4D',width:4,dasharray:'10 8',opacity:.88});
        function red(x,y,rx,ry,rot){ return g.ellipse(rx*2,ry*2).center(x,y).fill('#C82348').opacity(.88).rotate(rot,x,y); }
        function platelet(x,y,r){ return g.circle(r*2).center(x,y).fill('#D98A00').opacity(.96); }
        function pathogen(x,y){
          var pg = g.group().translate(x,y);
          pg.circle(32).center(0,0).fill('#0F766E');
          [[0,-25,0,-18],[0,18,0,25],[-25,0,-18,0],[18,0,25,0],[-18,-18,-13,-13],[18,18,13,13],[-18,18,-13,13],[18,-18,13,-13]].forEach(function(a){ pg.line(a[0],a[1],a[2],a[3]).stroke({color:'#0F766E',width:4,linecap:'round'}); });
          return pg;
        }
        var moving = [red(86,132,23,16,-20), red(135,180,19,13,24), red(251,106,21,14,-18)];
        var white = g.group();
        white.circle(56).center(202,91).fill('#fff').stroke({color:'#1D5BBF',width:4});
        white.path('M192 87 C202 72 221 83 211 98 C206 108 187 103 192 87Z').fill('#DBEAFE').stroke({color:'#1D5BBF',width:2});
        [platelet(112,91,7), platelet(125,84,5), platelet(132,98,6)];
        var bad = pathogen(276,158);
        var labels = draw.group().font({family:'Noto Sans SC, sans-serif',size:12,weight:700});
        function label(x,y,w,txt,bg,fg){ labels.rect(w,26).move(x,y).radius(13).fill(bg); labels.text(txt).center(x+w/2,y+13).fill(fg); }
        label(28,28,76,'运输','#FCEBF0','#A81D4D'); label(238,30,76,'免疫','#DBEAFE','#1D5BBF'); label(28,222,76,'止血','#FEF3C7','#B45309'); label(238,222,76,'病原','#CCFBF1','#0F766E');
        draw.text('Body city under lens').font({family:'Noto Sans SC, sans-serif',size:15,weight:700}).fill('#A81D4D').move(102,250);
        if(!reduce){
          moving.forEach(function(c,i){ c.animate(3200+i*350,0,'now').dmove(i%2?7:-6,i%2?-5:5).loop(true,true); });
          white.animate(4200,0,'now').dmove(5,-4).loop(true,true);
          bad.animate(2600,0,'now').scale(1.08,1.08).loop(true,true);
        }
      })
      .catch(function(){ /* 保留 HTML 内联静态 <svg class="scope-svg"> 兜底 */ });
  }

  function initMermaid(){
    var nodes = $all('.mermaid');
    if(!nodes.length) return;
    var pal = getMermaidPalette(getCurrentPage());
    loadEsm('mermaid', CDN_LIBS.mermaid, 4500)
      .then(function(mod){
        var mermaid = mod.default || mod;
        mermaid.initialize({
          startOnLoad: false,
          theme: 'base',
          // 锁定 Mermaid 11.x 默认布局与视觉（12.x 默认改为 elk / neo / 120px 节点宽）
          layout: 'dagre',
          look: 'classic',
          flowchart: { minNodeWidth: 0, wrappingWidth: 200 },
          securityLevel: 'loose',
          themeVariables: {
            primaryColor: pal[0],
            primaryTextColor: '#102A2A',
            primaryBorderColor: pal[1],
            lineColor: pal[2],
            secondaryColor: '#FFF7D6',
            tertiaryColor: '#F7FAFC'
          }
        });
        return mermaid.run({ nodes: nodes });
      })
      .catch(function(){
        nodes.forEach(function(n){
          n.hidden = true;
          var card = n.closest ? n.closest('.mermaid-card') : n.parentNode;
          if(card && !card.querySelector('.mermaid-offline-note')){
            var p = document.createElement('p');
            p.className = 'mermaid-offline-note';
            p.textContent = '〔离线 / CDN 未就绪，机制流程图需联网加载 Mermaid 后渲染；要点请阅下方说明〕';
            card.appendChild(p);
          }
        });
      });
  }

  document.addEventListener('DOMContentLoaded', function(){
    initHeaderHeight();
    initDynamicNavigation();
    initMenus();
    initPageOutline();
    initProgressBar();
    initChapterSearch();
    initGlossarySearch();
    initChart();
    initSvg();
    initMermaid();
  });
  window.addEventListener('resize', initHeaderHeight);
})();