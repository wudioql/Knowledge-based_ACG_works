# ACGN 知识手册构建委托模板

> **定位**：面向人类的轻量填写表单。
> - **如果你的环境支持加载 Agent Skill（推荐）**：不必填表，直接加载 `acgn-handbook-builder-skill/` 后说一句「使用 acgn-handbook-builder，帮我写《作品名》的知识手册」即可。
> - **如果你的环境不支持 Skill 目录**：从下面任选一档填好，连同单文件规则包 `02-ACGN手册构建规则文件.md` 一起发给 Agent。
>
> 完整的字段字典、默认推断规则、知识模型决策树与 `_data/handbooks.json` 文案规范，均以唯一真源 `acgn-handbook-builder-skill/references/intake-and-commission.md`（已自动编译进 `02` 附录 A）为准。

---

## 1. 极简版委托（推荐：30 秒开局）

```text
请为《<作品名>》构建一个纯前端 ACGN 知识手册，严格遵守我附上的《02-ACGN手册构建规则文件.md》。
目标仓库是 https://github.com/wudioql/Knowledge-based_ACG_works（产物放入 doc/<folder>/），你只负责产出手册目录本体与 _data/handbooks.json 新增条目建议，不直接修改仓库接入文件。

- 输出目录：<工作目录>/<folder>/
- 覆盖范围：（留空则由你推断最完整的完结媒介）
- 知识模型：（留空则由你按决策树推断，不默认三栏对照）
- 译名规则：（留空则按 简中官方 > 原文 > 英文通行 > 暂译）
- 风格方向：（留空则从作品世界观内部物件提取隐喻）
- 重点参考链接：<可选 URL>

请先完成初步侦察（第一分钟即启用 source-register.md 记录侦察信源）与留空字段推断，产出 Plan + Checklist（含真实样例知识单元、分章「深度研究方案」、「我替用户拍的板」四列表、止损线与 THEME-SOURCE 视觉来源设定），在 🔴 CHECKPOINT · 🛑 STOP 处停下等我确认；确认后再搭骨架，并按章开展深度研究与逐页构建（过程中可自主组合调用环境中合适的检索、前端设计或验证类 skills，并始终遵守本规则的验收底线）。
```

---

## 2. 标准版委托（想提前锁定偏好时用）

```markdown
请为《<中文名 / 原名>》构建纯前端静态知识手册，严格遵守附上的《02-ACGN手册构建规则文件.md》。
只产出手册目录本体与 `_data/handbooks.json` 条目建议。

### A. 范围与译名
- 输出目录：`<工作目录>/<folder>/`
- 媒介与覆盖范围：`<漫画 / 动画 / 小说 / 游戏，覆盖到第几卷/集>`
- 数据截止日期：`<YYYY-MM-DD，连载中必填>`
- 剧透策略：`<全剧透（默认） / 分页剧透提示 / 尽量避开结局>`
- 译名优先级：`<简中官方 > 原文 > 英文通行 > 暂译>`
- 必用 / 推荐信源：`<URL 列表>`

### B. 结构与模型
- 页面拆分：`<按篇章 / 分卷 / 知识域 / 混合；含 index / characters / glossary / references>`
- 主知识模型：`<机制拆解 | 谱系索引 | 流程工艺 | 空间势力地图 | 时间线因果链 | 案例问答 | 三项对照 | 自定义>`

### C. 视觉与交互
- 核心隐喻（取自作品世界观内部物件）：`<例如：标本柜 / 卷宗封条 / 航天遥测屏 / 食谱签>`
- 反同质化目标：`<点名不复用哪本已有手册的哪套构图与配色>`
- 版式决策三轴：`目录方位 <left|right|top|inline> · 显隐逻辑 <sticky|static|scroll|details|drawer> · 页内大纲 <独立侧栏|共用一栏|正文流内|折叠|无>`
- 顶栏模式：`<static（默认） | sticky（须单点配置 --topbar-h）>`
- 自建回顶按钮：`<需要（须避开右下角 #home-button 保留区并保留本作独立主题样式） | 不需要>`

先输出 Plan + Checklist 并停在 `🔴 CHECKPOINT · 🛑 STOP` 等我确认；交付时按 `PASS / FAIL / SKIP` 三态如实报告验证结果。
```

---

## 3. 结构化 YAML 委托（多卷大型作品用）

键集合与 `acgn-handbook-builder-skill/references/intake-and-commission.md` §1.3 严格一致（由 `tools/check_doc_consistency.py` 校验）：

```yaml
work:
  title_zh: ""
  title_original: ""
  title_en: ""
  creators: ""
  folder: ""                      # kebab-case，纯 ASCII 小写
  output_dir: "<工作目录>/<folder>/"
  media: ["manga", "anime"]       # manga|anime|novel|game|movie|other
  coverage: ""
  data_cutoff: ""                 # 连载中作品必填
  spoiler_policy: "全剧透"

structure:
  split_logic: "按篇章/分卷/时间线/地点/势力/知识域/混合"
  pages:
    - file: "index.html"
      title: "总览"
      purpose: "阅读路径、知识体系、按知识域索引、导航"
    - file: "characters.html"
      title: "人物志"
      purpose: "人物在知识体系中的功能、关系、命名依据"
    - file: "glossary.html"
      title: "术语表"
      purpose: "术语、设定、现实对应"
    - file: "references.html"
      title: "参考来源"
      purpose: "引用、信源分级、延伸阅读"

knowledge_model:
  type: "mechanism|taxonomy|process|map|timeline|qa|triad|custom"
  secondary: ""                   # 可选辅模型，只出现在专题页
  unit_prefix: "M"                # 编号前缀：M/T/P/G/E/Q/C/CH/TM
  unit_requirements:
    - "稳定编号与锚点（如 M-014 / id=\"m-014\"）"
    - "编号在索引与正文引用处可见（不只住在 id 属性里）"
    - "原作出处或触发情节"
    - "知识解释或分类位置"
    - "机制/流程/历史/案例/关系中的至少一种"
    - "可信度标签"
    - "边界说明"

naming:
  priority: ""
  first_occurrence_format: "中文名（原名）"
  notes: ""

sources:
  must_use: []
  recommended: []
  avoid_or_warn: []
  check_supervisor: true

visual:
  metaphor: ""                    # 从作品世界观内部的物件取，同步写入 style.css 顶部 THEME-SOURCE
  palette_hint: ""
  typography_hint: ""
  signature_component: ""
  topbar_mode: ""                 # sticky | static
  avoid_similarity_to: []
  layout_decisions:
    toc_side: ""                  # left | right | top | inline
    toc_behavior: ""              # sticky | static | scroll | details | drawer
    outline_form: ""              # 独立侧栏 | 与目录共用一栏 | 正文流内 | 折叠 | 无
    text_measure: ""              # 实测 ≤76 字/行
    breakpoint_jobs: []
    narrow_fallback: ""
    compared_with: ""

interactions:
  charts: ["timeline", "relationship", "flow"]
  filters: true
  glossary_popovers: true
  accessibility_priority: "high"
  float_widgets: "none"

validation:
  static_checks: true             # 五个 Python 静态脚本无条件执行
  browser_checks: true            # 真实浏览器审查 + 跨本比对
  report_skips_honestly: true     # 装不上浏览器记 SKIP，绝不写 PASS

handoff:
  produce_plan_first: true
  update_checklist: true
  final_handbooks_json_entry: true
```

---

## 4. CHECKPOINT 与交付验收速查

1. **CHECKPOINT 重点看两张表**：
   - **「我替用户拍的板」**：检查「问题 → 拍的值（推断）→ 依据 → 拍错的代价」，只改代价高的项；
   - **「止损线」**：确认骨架锁定、同一问题修满 3 轮换方案、收尾只认退出码证据。
2. **交付三件套**：八项收口摘要 + 可复制的 `_data/handbooks.json` 条目建议 JSON + 「已知限制 + 补跑命令」（凡 `SKIP` 项逐一点名）。
