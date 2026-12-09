# 委托输入与字段字典

> SKILL.md 的「Phase 0 接单」与「Phase 2 计划」会引用本文件。用户给的信息越少，越要读这里的**默认推断规则**，而不是把问题抛回给用户。
>
> 目录：1 三档委托模板 · 2 字段字典 · 3 缺字段时的默认推断 · 4 剧透策略 · 5 folder 命名 · 6 handbooks.json 条目规范 · 7 提问闸门 · 8 委托话术（直接复制给用户）
>
> 人类填写用的成品模板在 kit 根目录：`../../01-ACGN手册构建委托模板.md`（相对本文件；含极简 / 标准 / 完整 YAML 三档，与 `02` 规则文件同源，两边是同一份 schema）。**skill 被单独安装、找不到那层目录时不算缺依赖**——本文件 §1.3 的完整档 YAML 就是同一份 schema 的可执行副本，字段字典与推断规则都在下面。
>
> 本文件是模板的**机读侧**：字段字典、推断规则、取值约束。

---

## 1. 三档委托模板

用户可能用其中任意一档下单，也可能只说一句话。三档都要能接。

### 1.1 极简档（一句话）

```text
用 acgn-handbook-builder 帮我写《作品名》的知识手册。
```

处理方式：全部字段走第 3 节的默认推断，在 Phase 2 计划里逐条写明「推断值 + 依据 + 用户可改」。

### 1.2 标准档（推荐）

```text
作品：<中文名 / 原名 / 英文名>
媒介与范围：<漫画到第几卷 / 动画到第几集 / 游戏哪条路线>
剧透策略：<全剧透 / 分页提示 / 避开结局>
输出目录：<workspace>/<folder>/
页面拆分：<例如 总览 + 4 篇章页 + 3 专题页 + 人物 + 术语 + 参考>
知识模型：<留空则由 agent 推断>
译名规则：<官方简中 / B 站 / 港台 / 日文原名 / 自定>
风格方向：<3-5 个关键词，且与既有手册明显区分>
重点内容：<必须覆盖的人物、篇章、知识点、争议>
```

### 1.3 完整档（YAML，资料多、页面多时用）

```yaml
work:
  title_zh: ""
  title_original: ""
  title_en: ""
  creators: ""
  folder: ""                      # kebab-case，见第 5 节
  output_dir: "<workspace>/<folder>/"
  media: ["manga", "anime"]       # manga|anime|novel|game|movie|other
  data_cutoff: ""                 # 连载中作品必填；缺了就按最新可查卷填并在计划里标注
  coverage: ""                    # 覆盖到第几卷/集/路线
  spoiler_policy: "全剧透"        # 见第 4 节

structure:
  split_logic: "按篇章/分卷/时间线/地点/势力/知识域/混合"
  pages:
    - file: "index.html"
      title: "总览"
      purpose: "阅读路径、知识体系、导航"
    - file: "characters.html"
      title: "人物志"
      purpose: "人物、关系、命名、角色功能"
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
    - "稳定编号/锚点"
    - "原作出处或触发情节"
    - "知识解释或分类位置"
    - "机制/流程/历史/案例/关系中的至少一种"
    - "可信度标签"
    - "边界说明"

naming:
  priority: ""                    # 译名优先级链
  first_occurrence_format: ""     # 例：中文名（假名/原名）
  notes: ""

sources:
  must_use: []
  recommended: []
  avoid_or_warn: []
  check_supervisor: true          # 是否查监修者 / 专业顾问（有则升为 authoritative 级信源）

visual:
  metaphor: ""
  palette_hint: ""
  typography_hint: ""
  topbar_mode: ""               # 顶栏是否常驻：sticky | static（sticky = 跳转与回跳要让开顶栏高度）
  signature_component: ""
  avoid_similarity_to: []         # 反同质化目标，要点名具体对象
  layout_decisions:               # 六个决策位；前三条 = 12c 在渲染后比对的三轴
    toc_side: ""                  # left|right|top|inline
    toc_behavior: ""              # sticky|static|scroll|details|drawer
    outline_form: ""              # 独立侧栏|与目录共用一栏|正文流内|折叠|不设
    text_measure: ""              # 正文列数 × 测量宽度（实测 ≤76 字/行，验证项 22）
    breakpoint_jobs: []           # 每档断点各改变什么
    narrow_fallback: ""           # 窄屏单元降级形态
    compared_with: ""             # 与哪本比过、前三条里哪几条刻意不同；空 = 计划阶段不算填完
    # 不要求与别本错开：断点数值、卡片 minmax 的 N、类名与属性名前缀（12c 一律不看）

interactions:
  charts: ["timeline", "relationship", "flow"]
  filters: true
  glossary_popovers: true
  accessibility_priority: "high"
  float_widgets: "none"            # 默认无；要加就按第 10 节保留区规则让开注入按钮

validation:
  static_checks: true             # 四个 Python 静态脚本，无第三方依赖，无条件执行
  browser_checks: true             # Tab / 焦点 / 图表 / 溢出 / 降级 / 对比度 / 测度 / 节奏
  report_skips_honestly: true      # 装不上浏览器就记 SKIP 并写进已知限制，不许写 PASS

handoff:
  produce_plan_first: true
  update_checklist: true
  final_handbooks_json_entry: true
```

---

## 2. 字段字典

| 字段 | 含义 | 取值约束 | 影响 |
|---|---|---|---|
| `folder` | 手册目录名，也是仓库内 `doc/<folder>/` 的名字 | kebab-case，纯 ASCII 小写 | 目录名、注册条目、内部相对链接 |
| `coverage` | 覆盖范围 | 明确到卷/集/章/路线 | 页面拆分、剧透策略、事实边界 |
| `spoiler_policy` | 剧透策略 | 见第 4 节三种 | 每页开头是否加提示条、结局类内容如何折叠 |
| `split_logic` | 页面拆分逻辑 | 篇章/分卷/时间线/地点/势力/知识域/混合 | 页面数量与命名 |
| `knowledge_model.type` | 知识模型 | 见 `references/knowledge-models.md` | 知识单元字段、展示组件、验证口径 |
| `naming.priority` | 译名优先级链 | 用 `>` 连接，例：简中官方 > 原文 > 英文通行 > 自译 | 全站命名一致性 |
| `naming.first_occurrence_format` | 首次出现格式 | 例：`中文名（假名/原名）` | 正文写作规范、可脚本校验 |
| `sources.avoid_or_warn` | 慎用信源 | 同人 Wiki、论坛、二创视频、无出处整理 | 可信度标签、参考页分类 |
| `visual.avoid_similarity_to` | 反同质化目标 | 已有手册名或视觉套路 | 主题工厂约束 |
| `visual.topbar_mode` | 顶栏是否常驻 | `sticky` \| `static`；填 `sticky` 时要一并给出实测顶栏高度与窄屏是否换行 | 成品要不要为常驻顶栏留滚动偏移、留多少（`02` §7.6b） |
| `visual.layout_decisions` | 版式决策位 | 目录方位 / 目录显隐逻辑 / 页内大纲形态 / 正文列数与测度 / 每档断点改变什么 / 窄屏降级 | 前三个决定成品排布，`check_layout_similarity.mjs`（12c）在渲染后拿它们与兄弟手册比；后三个只需自洽 |
| `visual.layout_decisions.*` | 上面六条的键名 | `toc_side` / `toc_behavior` / `outline_form` / `text_measure` / `breakpoint_jobs` / `narrow_fallback` + `compared_with`（与哪本比过、差在哪几条） | 与 `01` 模板一一对应；`compared_with` 为空时计划阶段不算填完 |
| — | **不要求填的** | 断点具体数值、卡片 `minmax(N,1fr)` 的 N、类名与自定义属性前缀 | 这些雷同是巧合不是抄袭；写进计划也只当实现细节，12c 一律不看 |
| `interactions.accessibility_priority` | 可访问性优先级 | high 默认 | 是否给知识单元加键盘停靠点 |
| `handoff.produce_plan_first` | 是否先计划后建 | 默认 true | 是否在 Phase 2 后停下 |
| `interactions.float_widgets` | 本站自加的悬浮控件（回顶、主题切换、书签等） | 不得占用部署注入按钮的右下角保留区；同列堆叠须留 ≥10px | 悬浮控件定位与 `:hover` 行为；`check_float_zone.py` 静态判 |

---

## 3. 缺字段时的默认推断（不要问，先推断再让用户确认）

| 缺失字段 | 默认推断规则 |
|---|---|
| `folder` | 取作品英文名或罗马音的 kebab-case；有歧义时加媒介后缀，如 `dr-stone`、`vinland-saga` |
| `output_dir` | `<workspace>/<folder>/`，`<workspace>` 用当前运行时的工作目录根 |
| `media` / `coverage` | 研究后取**信息最完整且已完结的媒介**为主，其余列为补充；连载中作品覆盖到已公开最新卷/集，并在总览页写明数据截止日期 |
| `spoiler_policy` | 默认「全剧透 + 页首提示条」（知识手册以知识完整性优先） |
| `split_logic` | 叙事驱动作品按篇章；知识域驱动作品按知识域；两者都强则混合（篇章页 + 专题页） |
| `knowledge_model.type` | 按 `references/knowledge-models.md` 的决策树推断，**不默认三项对照** |
| `naming.priority` | 简中官方/出版方 > 原文（附假名/原名）> 英文通行名 > 暂译（标注） |
| `first_occurrence_format` | `中文名（原名）`，术语同理 |
| `visual` | 从作品的世界观物件里取核心隐喻，避开已有手册常见的「深色卡片 + 霓虹强调色」通用套路 |
| `charts` | 只在关系/流程/时间/分布确实需要时使用；参考页、术语表默认不配图 |
| `visual.topbar_mode` | 默认 `static`（页头随正文滚走）。填 `sticky` 时，把骨架的 `--topbar-h` 从 `0px` 改成实测高度——跳转偏移与回跳偏移都从这一个数走 |
| `layout_decisions` | 按 `visual-theme-factory.md` §4 的节奏默认几何起值，**再逐本改**：断点由本作卡片宽与导航宽推导；计划里必须写「与哪本比过、前三条决策位分别差在哪」。类名前缀与断点数值不要求错开——改名不是修复，12c 也不看它们 |
| `interactions.float_widgets` | 默认「只有一个回顶按钮，放在注入按钮**下方**（`bottom ≤ 1.5rem`、间隙 ≥8px、`:hover` 只变色不放大）」；用户没提就别主动加第二个悬浮控件 |
| `produce_plan_first` | 默认 true |

推断结果必须以「推断值 ← 依据」的形式写进 `01-plan-checklist.md`，用户在 CHECKPOINT 上一次性改。

---

## 4. 剧透策略

| 取值 | 页面表现 | 适用 |
|---|---|---|
| 全剧透 | 首页与每个内容页顶部固定一条 `role="note"` 的提示条：本手册覆盖全部剧情 | 知识密度优先、读者多为读毕者 |
| 分页剧透提示 | 每页顶部标注该页覆盖范围（如「覆盖至第 4 卷」），跨范围内容折叠在 `<details>` 中 | 连载中作品、边读边查 |
| 尽量避开结局 | 结局相关知识点仍收录，但正文只写机制、不写结局事件；结局条目集中在单页并显著标注 | 用户明确要求 |

三种策略都不得靠「不写」来实现——知识单元该收录就收录，差别在**呈现与提示**。

---

## 5. folder 命名

- 纯 ASCII 小写 kebab-case，不含空格、中文、下划线；
- 优先用作品通行英文名或罗马音；
- 同一作品多手册时加限定后缀：`dr-stone-chemistry`；
- 不使用版本号后缀（`-v2`）；改版覆盖原目录。

---

## 6. `handbooks.json` 条目规范

```json
{
  "folder": "<folder>",
  "title": "<作品中文名>",
  "subtitle": "<主题域 + 手册/全鉴，6-13 字>",
  "domains": ["natural", "social", "humanities", "applied"],
  "medium": ["manga", "anime"],
  "tags": ["<知识域1>", "<知识域2>", "<知识域3>", "<知识域4>"],
  "summary": "<25-34 字一句话，句末带句号。>",
  "scale": "<主体 9 卷 + 外传 / 人物 / 术语 / 参考>",
  "structure": "<分卷主线 + 领域索引，适合按主题推进阅读。>",
  "startHere": "<先读总览，再按第 1 卷主线推进。>"
}
```

字段约束：

| 字段 | 约束 |
|---|---|
| `folder` | 必须与实际目录名逐字相同 |
| `domains` | `natural` 自然科学、`applied` 应用/工程、`social` 社会科学、`humanities` 人文学科；多选；只填**手册真正展开过的**领域 |
| `medium` | `manga`、`anime`、`novel`、`game`、`movie`、`other`；多选 |

描述性字段的写法与字数（**对齐已有 7 条**，不是判文案好坏）：

| 字段 | 字数 | 写法 |
|---|---|---|
| `subtitle` | 6–13 字 | 名词短语「主题域 + 手册 / 全鉴」；不加句号，不写书名号 |
| `tags` | 4–6 个，每项 2–9 字，**字数之和 12–30** | 具体知识域名词（写「地质学」不写「震撼」，也不写「三方对照笔记法」这类读法名——它属于 `structure` 的后半句）；项内不带标点 |
| `summary` | 25–34 字 | 一句话：从作品内部线索切入 + 落到真实知识域；并列项用顿号，句末带「。」 |
| `scale` | 7–45 字 | 计数式短语「主体 N 卷/部 + 附加系列 / 辅助页类型」；要带数字，**不加句号**（它是清单不是句子） |
| `structure` | 27–35 字 | 「A + B（+ C），适合…阅读 / 推进。」前半写组织方式，后半给建议读法，带句号 |
| `startHere` | 18–32 字 | 「先…，再…（，最后…）。」散文式阅读路径，**不写 href / URL**；句里点到的页面必须在手册目录里真实存在 |

为什么要卡字数：首页卡片是同排渲染的，字数差一倍时读者先看到「不齐」而不是「谁写得好」。
这几个字段仓库都有自动兜底，留空不报错，但会掉成通用文案，与手工写过的那几条并排就露馅。

可跑：`python3 acgn-handbook-builder-skill/scripts/check_handbook_entry.py doc/<folder>`（读仓库的 `_data/handbooks.json`，按上面六个区间逐字段比对；它不在七步验证里——判的是注册表文案而非手册内部；独立使用 skill 时没有注册表就记 SKIP）。

交付时只**输出这段 JSON 建议**，不直接修改目标仓库的 `_data/handbooks.json`。

### 视觉身份的来源存档（生成期就要写，不是事后补）

委托里「风格方向」那一栏，落到代码上要多做一件事：在 `_shared/style.css` 顶部写一段 `THEME-SOURCE` 注释块，把八行视觉设定里的六位取值**连它在作品里对应的具体物**一起记下来。

理由：12d 只判「六位撞不撞」，它区分不了「有理由的不一样」和「为了不撞而调的数」。没有这份存档，12d 的最省力解法就是「撞了就把数字改一改」——六位不再撞，页面却没有更像那部作品。

可跑：`python3 agent-kit/tools/check_identity_source.py <handbook-dir>`（或 `doc --all`）。它判：块在不在、某位理由是否留空、理由是否只堆「现代简洁高级感」这类通用词（判据是「剥掉通用词后还剩不剩内容」）。**它抓不住「把数字改到不撞、理由原封不动」**——这一步仍要人看。它是独立入口，不在 `verify_all.sh` 的步里。

---

## 7. 提问闸门（最多 4 个）

只在以下四类情况提问，其余一律先推断：

1. **作品标题多义** — 同名不同作，或漫画/动画/游戏差异大到影响结构；
2. **覆盖范围显著改变结构** — 例如只做第一部还是做完整系列，页面数会差一倍；
3. **译名冲突影响全站命名** — 官方译名与通行译名分裂，且用户群体明显偏好其一；
4. **用户要求与「纯前端静态手册」目标冲突** — 例如要求后端搜索、账号系统、抓取实时数据。

提问格式：一次性列出，每个问题给 2-3 个可选项 + 一个推荐默认值，用户不回答也能按默认继续。

**范围有歧义时先核对再动手**：用户说「这个功能不该有」「这里体验不对」这类反馈时，先列出 2-3 种具体理解请对方确认，再改——「改的范围不对」是返工的主要来源（详见 `validation-playbook.md` 第 7 节）。

---

## 8. 委托话术（直接复制给用户）

用户不想填表时，把这段话贴回去，让他填空或只填第一行：

```text
使用 acgn-handbook-builder，帮我写《作品名》的知识手册。
- 输出目录：<workspace>/<folder>/
- 覆盖范围：
- 页面拆分：
- 知识模型：（留空由你推断）
- 译名规则：
- 风格方向：
- 重点内容：
先研究并推断留空字段，产出 Plan + Checklist 后停下等我确认；确认后再搭骨架、逐页构建、跑七步验证。
```

收到这种委托就正常走 Phase 0-2；`知识模型` 留空**不是**提问理由。
