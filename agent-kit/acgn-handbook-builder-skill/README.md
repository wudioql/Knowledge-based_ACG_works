# acgn-handbook-builder

为单个 ACGN 作品构建可独立浏览的**纯前端知识手册**的 Agent Skill。

产物不是剧情复述，而是一个可检索的知识体系：每个知识点有编号、有原作出处、有现实解释、有可信度标签、能被索引发现、能被键盘访问、能在图表库挂掉时仍然可读。

目标仓库：`https://github.com/wudioql/Knowledge-based_ACG_works`，手册最终放入 `doc/<folder>/`，由维护者在 `_data/handbooks.json` 登记——Agent 只产出手册目录本体与条目建议。

---

## 安装

装不上也不影响使用，三层退让见 `references/install-and-runtime-neutrality.md`：

```text
① 有 skills 机制：把本目录复制/软链到 <skills-root>/acgn-handbook-builder/
② 只认目录：在项目说明里加一句「构建 ACGN 手册时读取 <path>/SKILL.md 并按其 Phase 执行」
③ 什么都没有：把 SKILL.md 当规则文件读进上下文（细则按 references/ 再喂）
```

本 skill 是 **runtime-neutral** 的：不依赖任何特定 agent 产品的私有工具、路径或权限，也不需要目标仓库写权限。

依赖：

```bash
# 静态层（5 个 Python 脚本）：只要 Python 3，无第三方包 —— 没有借口 SKIP
python3 --version

# 运行时层（真实浏览器审查 + 跨本版式决策比对）：Node 18+ 与 playwright
npm i -D playwright && npx playwright install chromium
npx playwright install-deps chromium   # 缺 libnspr4/libnss3 等系统库时需要 root

# 跨本比对还要语料：verify_all.sh 的第三个参数传站点仓库的 doc/（或 HANDBOOK_CORPUS）
# 缺任一条件 → 对应那步记 SKIP（不是 PASS），汇总行会提示必须写进「已知限制」
```

浏览器装不上就记 `SKIP`，**不要写成 `PASS`**（口径见 `references/validation-playbook.md` 第 1、5 节）。本包不附带 `node_modules`，也不附带 `__pycache__`——保持「复制目录即可用」；跑过浏览器审查后若留下缓存，交付前清掉。

---

## 用法

```text
使用 acgn-handbook-builder，帮我写《作品名》的知识手册。
```

只给一个作品名就够。Skill 会自动研究、推断覆盖范围与知识模型与视觉主题，产出计划后**停下等你确认**，确认后搭骨架、逐页填内容、跑七步验证、给出注册条目建议。

审查已有手册也走本 skill：跳到 Phase 5 的七步验证，按三态口径报告，不改仓库接入文件。

---

## 目录结构

```text
acgn-handbook-builder/
├── SKILL.md                              主流程 Phase 0-6 + 三条上不了脚本的纪律 + 边界 + 工作台交接（progress/blocked）+「我替用户拍的板」+ 止损线 + 反向验证 + 失败模式表 + 反模式黑名单
├── README.md                             本文件
├── test-prompts.json                     12 条测试场景（典型 / 边界 / 失败，含两个越界场景与「修不动想糊过去」）
├── evals/evals.json                      11 条具名 eval（expected_output + expectations，均可判定）
├── references/                           渐进披露：按 Phase 按需读取，每个文件开头有「何时读」与目录
│   ├── intake-and-commission.md          委托模板、字段字典、默认推断、剧透策略、folder、handbooks.json、提问闸门
│   ├── knowledge-models.md              决策树、八种模型详解、单元契约、可信度标签、三项对照反例、收尾自检
│   ├── research-and-sources.md          七类清单、信源优先级、登记表、缓存、限流判定、参考页分类、事实边界
│   ├── frontend-engineering.md          页面骨架契约、共享脚本契约、键盘可达、ARIA、脚本顺序、宽图、降级、溢出、对比度、右下角保留区
│   ├── visual-theme-factory.md          八行视觉设定（含视觉身份来源存档）、隐喻库、色彩系统、各节奏默认几何、标志组件、AI 味闸门与动效表、反同质化自检（C1-C10）、CSS 契约与手感参数
│   ├── validation-playbook.md           三态口径、26 项检查矩阵、无浏览器处理、回归纪律、审查方法论、结果表
│   ├── failure-modes.md                 触发→一线修复→兜底 全表 + 死代码与技术债 + 相关簇提醒
│   └── install-and-runtime-neutrality.md 三层安装、依赖、语言策略、运行时中立扫描、无构建链原则
├── assets/
│   ├── scaffold/                         起步骨架：5 页 + 共享 CSS/JS（验证套件全通过，可直接复制）
│   └── workbench/                        计划清单 / 来源登记表 / 研究笔记 / 验证结果表 / progress.md（会话外记忆）/ blocked.md（有受阻项才建）
└── scripts/
    ├── verify_all.sh                     一键跑完整验证套件，汇总三态（零外层目录依赖，拷贝本目录即可独立运行）
    ├── check_structure.py                结构 / 可访问性骨架 / 编号体系 / CSS 陷阱 / 缓存指纹 / 孤儿类 / 正文纯净
    ├── check_links.py                    站内链接、跨页锚点、资源路径（外链只登记不请求）
    ├── check_index_coverage.py           索引覆盖率、可见编号、「详见」承诺、术语回链
    ├── check_float_zone.py               右下角保留区：手册悬浮元素与站点返回主页按钮是否相交
    ├── check_identity_source.py          视觉身份来源检查：THEME-SOURCE 注释块在不在、设计依据是否落回作品世界观
    ├── check_layout_overlap.mjs          版面重合度提示项（12d）：渲染后比对 DOM 版面轴与整体重合度（阈值 0.75，需 chromium + 语料）
    ├── check_layout_similarity.mjs       跨本版式决策比对（12c）：渲染后比目录方位 / 显隐逻辑 / 大纲形态（需 chromium + 语料）
    └── browser_audit.mjs                 真实浏览器运行时审查（Tab/焦点/图表/溢出/降级/对比度/ARIA/保留区四视口/正文测度/区块节奏/顶栏遮挡）
```

---

## 验证

```bash
bash scripts/verify_all.sh <handbook-dir> [audits-dir] [corpus-dir]
```

两个可省参数的默认值不是随手定的：省略 `corpus-dir` 时，脚本会向上找第一个含 ≥2 个子目录的 `doc/`
（站点仓库里跑真手册时不用传，`<仓库>/doc` 会被自动认出）；省略 `audits-dir` 时，报告落在手册同级的
`audits/`，但**若上层存在 `_data/handbooks.json`（即这是站点仓库），改落仓库根的 `.agent-audits/`**——
站点的项目校验把 `doc/` 下每个子目录都当成一本手册，报告写进 `doc/audits/` 会凭空多一条未登记警告。
接入站点仓库时顺手把 `.agent-audits/` 加进 `.gitignore`。

| 层 | 依赖 | 查什么 |
|---|---|---|
| 结构 | Python 标准库 | 页面/单元数、编号与 id 唯一性（含跨页）、标题层级、单 main、skip link、nav label、`<html lang>`、可信度取值、CDN 锁版本、正文纯净、CSS 陷阱、单元编号可见出现 |
| 链接 | Python 标准库 | 站内链接、跨页锚点、资源路径、绝对路径 |
| 索引 | Python 标准库 | 单元被引用覆盖率 ≥95%、可见编号覆盖、「详见」兑现、术语回链 |
| 版面重合度（12d，主判据） | Node + playwright | 从 DOM 量 9 条版面轴（目录方位 / 版心 / 首屏栏数 / hero 形态 / 明暗 / 深色块 / 标题量级 / 首屏图形 / 标题对齐），问「有没有哪一对整体同构又同脸」，阈值 0.75。**提示项，不阻断交付**。缺语料或浏览器记 SKIP |
| 视觉身份六位（12d，描述用） | Node + playwright | 字号反差 / 接地 / 主色 / 圆角 / 字面 / 动效，用来描述这本长什么样、并生成 THEME-SOURCE 的来源存档。撞位**不再当判据**（4 位是常量，见 `check_layout_overlap.mjs` 文件头） |
| 保留区 | Python 标准库 | 右下角悬浮元素的矩形与站点注入的「返回主页」按钮保留区是否相交：`px/rem/calc` 折算、`var()` 解析、同列堆叠间隙 ≥10px、回顶在下方时 `bottom ≤1.5rem` 且间隙 ≥8px、`:hover` 放大是否吃掉间隙；静态判不了的记「未判定」交运行时层 |
| 跨本版式决策（12c） | Node + playwright + 语料 | **渲染后**比三项决策：目录方位、目录与大纲的显隐逻辑、页内大纲形态——容器盒子相对 `main` 的几何关系推方位，`position` 与滚动余量推工作方式，页内锚点占比推用途，全部与类名无关。三档视口 × 取样页 = 可比组，≥60% 同值记该轴命中，三轴全中 FAIL、两轴 WARN；两边都没有目录栏的组不计入。首页构图、正文最宽段落、栅格轨道数、类名重合只作报告。无语料或无浏览器 → SKIP |
| 运行时 | Node + playwright | Tab 顺序、锚点焦点、目录高亮、图表渲染、4 档视口溢出、CDN 拦截降级、悬停/焦点对比度、控制台报错、ARIA 状态、右下角保留区四视口、正文测度（>92 字/行 FAIL）、区块节奏（≥3 块仅 ≤2 形态 → WARN）、常驻顶栏遮挡跳转与 Shift+Tab 回跳（被压多少 px；整块被遮 = 缺陷口径，均记 WARN） |

退出码：`verify_all.sh` 返回 `0` 无 FAIL / `1` 有 FAIL / `2` 参数错误；`browser_audit.mjs` 另有 `3` = 浏览器不可用 → 记 SKIP。

### 自检（脚本对自带骨架的实测结果）

```text
verify_all（骨架 + 语料 + chromium）        PASS 6 · FAIL 0 · SKIP 0；浏览器审查 FAIL 0 · WARN 0
verify_all（骨架 + 语料，无 playwright）     PASS 4 · FAIL 0 · SKIP 2   ← 12c 与运行时各记一次 SKIP
verify_all（骨架 + chromium，无语料）        PASS 5 · FAIL 0 · SKIP 1   ← 没比过就是没比过
负向 1（把一本已上线手册逐字节复制一份再互比）  FAIL 2 · WARN 0：与原本、与 maoyuu 都是 3/3 轴全撞
负向 2（骨架副本 38 个类名/属性名全加 q- 前缀） 仍 FAIL：三轴 6/6 组同，类名重合 0% —— 改名不算修复
骨架两轴实测（20 组 × 1920）                方位 左/右/上/同列、工作方式 粘住/静态/内滚/折叠/抽屉 各自生效
```

负向测试同样要跑：往骨架里注入跳级标题、非法 `data-cred`、删 skip link、死链、死锚点、TODO 残留、CDN 未锁版本、裸 `1fr`、`opacity:0` 隐藏、滚动容器不可聚焦、缺文字降级、「详见」无链接——脚本必须全部抓到（漏一条就是脚本的缺陷，不是骨架的运气）。

---

## 设计要点

- **不默认三栏对照。** 八种知识模型走决策树选，三项对照排在第七位——它最容易被滥用：硬凑的第三栏长期空着，还在窄屏被压到不可读。三条准入缺一就换模型。
- **复用工程方法，不复用视觉皮肤。** 骨架给的是工程契约（结构、脚本、可访问性、CSS 陷阱），配色/字体/组件必须整套重做。
- **可发现性是硬指标。** 内容存在但从任何索引都找不到，等于不存在——脚本卡 95% 覆盖率，并要求引用处写出可见编号。
- **运行时问题只能运行时验。** Tab、焦点、滚动、图表尺寸、渲染颜色、`defer` 顺序，grep 与 jsdom 都判断不了。
- **三态口径。** `PASS / FAIL / SKIP` 由退出码决定；「代码看起来对」不是 PASS。
- **渐进披露。** `SKILL.md` 只放流程与边界，细则按 Phase 现取（`references/` 里按需读），避免开场吃满上下文。它已经长到 480 余行——**别在这里补细则**，能进 reference 的都进 reference；行数本身不设上限，设上限只会逼出压缩过的、看不懂的句子。
- **把「拍板」和「崩溃」写成可核对的表。** 没问出口的默认值列成「问题 → 拍的值 → 凭什么 → 拍错的代价」，用户在 CHECKPOINT 一眼改完；换会话靠 `progress.md` 续、卡住了靠 `blocked.md`（有第一条才建）带着选项交回用户；同一项修满 3 轮就换方案，不靠「再试一次」。这三条脚本判不出对错，但判得出**有没有写**——`tools/check_doc_consistency.py` 会核对它们是否在规则层与执行层同时出现。

---

## 改这个 skill 之后怎么验

1. `bash scripts/verify_all.sh assets/scaffold` —— 骨架必须仍是全绿（改了脚本或骨架就跑）；
2. 注入缺陷跑一遍负向测试，确认新加的检查**真的会报错**；
3. 按 `test-prompts.json` / `evals/evals.json` 逐条核对 `expected` 里的可判定行为；
4. 跑 `references/install-and-runtime-neutrality.md` 第 6 节的两道扫描（运行时中立 + 软化措辞），命中即改到零。

两份评测数据各有格式与用途：

- `evals/evals.json`：`expected_output` 描述「什么算成功」，`expectations` 是逐条可判定的陈述句，外加 `files` 列出需要的输入文件。用于**带 skill vs 不带 skill** 的对比跑。
- `test-prompts.json`：`id` / `prompt` / `expected`，`kind` 与 `scenario` 标注典型 / 边界 / 失败。用于**改完 skill 后逐条走一遍**，看流程是否还能走通。

评分口径提醒：给 skill 打绝对分只适合决定「先改哪个」；「改完是否更好」要么用 paired 同 judge 比较，要么用上面这种可客观复现的二值证据。详见 `references/validation-playbook.md` 第 9 节。
