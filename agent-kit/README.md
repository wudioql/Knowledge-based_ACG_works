# ACGN 手册 Agent 委托包

把「给 Agent 做一个新 ACGN 知识手册」标准化，并且**把规则变成能跑的东西**：填一份很短的作品需求，或直接调 skill，Agent 就会研究、推断、先给计划、等你确认，再搭骨架、逐页填内容、跑七步验证、给出注册条目建议。

`01`-`04` 是人读的规则与依据，`acgn-handbook-builder-skill/` 是同一套规则的可执行版本。两侧**刻意各留一份完整叙述**（`02` 要能单独喂给 Agent，skill 要能单独安装），
所以一致性不靠自觉，靠跑：`python3 tools/check_doc_consistency.py` 把阈值、枚举、项数、脚本清单与委托 YAML 的键集从脚本和骨架里解析出来当基准，
逐处核对两侧文档；漂了就 exit 1 并打印 `file:line`。判据本身以代码为真源——文档与脚本不一致时，改文档。

目标仓库：`https://github.com/wudioql/Knowledge-based_ACG_works`。新手册最终由维护者手动放入该仓库的 `doc/<folder>/`，并在 `_data/handbooks.json` 登记；Agent 只负责产出手册本体与注册条目建议。

---

## 两条使用路径

### A. 用 skill（推荐）

装了 `acgn-handbook-builder-skill/` 之后，一句话就能开工：

```text
使用 acgn-handbook-builder，帮我写《作品名》的知识手册。
```

Skill 会自动研究、推断覆盖范围与知识模型与视觉主题，产出计划后**停下等你确认**，确认后搭骨架、逐页填内容、跑七步验证、给出注册条目建议。它自带验证脚本与起步骨架，`01`-`03` 里的规则都已内建。

### 过程纪律（两条路径都有）

`leader` 一类的任务书 skill 最有用的地方不是「怎么写需求」，而是**把过程中会静默崩掉的地方写成可核对的表**。这套 kit 借了五条机制、没借角色设定与字数上限：

| 机制 | 落在哪 | 用户看到什么 |
|---|---|---|
| 默认值要可见 | Phase 2「我替用户拍的板」+ `01` 留空推断说明 | 四列表：问题 → 拍的值 → 凭什么 → **拍错的代价**；CHECKPOINT 一次改完 |
| 进度要落盘 | 工作台 `progress.md`（有内容才建） | 换会话 / 被截断后从断点续，不重做已完成页 |
| 由用户裁定的才停 | 工作台 `blocked.md`（有第一条才建） | 每条带「选项 A / 选项 B + 推荐」，回一句话即可 |
| 修不动就换路 | Phase 2 止损线 + 黑名单第 25 条 | 同一验证项修满 3 轮换方案，不靠「再试一次」 |
| 坏掉的检查不报错 | Phase 5 反向验证 | 交付时贴出「注入缺陷变红 → 还原变绿」两段原文 |

这些条款不是靠自觉：`tools/check_doc_consistency.py` 会核对关键词在规则层（`SKILL.md` / `02`）与执行层（workbench 模板 / `01` / `03`）同时出现，并检查两份模板真的存在。

### B. 手写委托（环境没有 skill 时）

```text
填 01 的委托模板 + 附上 02 规则文件
```

复杂作品再附 `03`。两条路径的规则内容一致，差别只在于 skill 把规则变成了可执行的脚本与骨架。

---

## 文件说明

| 文件 | 用途 | 什么时候用 |
|---|---|---|
| `01-ACGN手册构建委托模板.md` | 三档委托格式（极简/标准/完整 YAML）+ 字段留空时的默认推断表 + 交付八项与 `handbooks.json` 约束 | 每次新开作品时填 |
| `02-ACGN手册构建规则文件.md` | 给 Agent 的通用规则：边界、研究、架构、译名、视觉、前端、可访问性、图表、验证（26 项矩阵）、交付、反模式黑名单，**含「规则 ↔ skill ↔ 脚本检查项」映射** | 每次委托都附上 |
| `03-ACGN手册构建经验总结.md` | 13 节可执行检查点 + 12b 五条过程兜底（幻觉命令 / 失忆 / 作弊达标 / 一条道走到黑 / 静默事故），每条给「怎么测」并标出对应脚本 | 复杂手册或审查阶段附上 |
| `04-设计取舍与验证记录.md` | 四份产物怎么分工、每条规则落在哪一层、明确不做的事、实跑数字、已知限制 | 想知道「为什么是这一套」时读 |
| `acgn-handbook-builder-skill/` | 可安装的 Agent Skill：规则的可执行版本（脚本 + 骨架 + 模板 + evals） | 直接调用 |
| `tools/check_doc_consistency.py` | kit 自检：`01`-`04` ↔ skill ↔ 脚本的共享事实一致性（48 项断言，零依赖） | 改完任何一侧之后跑一遍 |
| `tools/fix_legacy_a11y.py` | 存量手册的静态缺陷清算（skip-link / 重复 nav 标签 / 标题跳级 / 补 h1），幂等；同时维护 `legacy-a11y-baseline.json` 作欠账上限 | 接手旧手册，或 CI 报 baseline 回退时 |

---

## Skill 目录一览

```text
acgn-handbook-builder-skill/
├── SKILL.md                  主流程 Phase 0-6 + 边界（含右下角保留区）+ 工作台交接（progress / blocked）+「我替用户拍的板」+ 止损线 + 失败模式表 + 25 条反模式黑名单 + 交付前两道扫描
├── README.md                 安装、用法、七步验证说明、改完 skill 怎么自测
├── test-prompts.json         13 个测试场景（典型 / 边界 / 失败，含两个越界场景、既有手册扫描、拷贝血缘、「修不动想糊过去」与「照抄别本视觉身份」各一个）
├── evals/evals.json          11 条具名 eval（id / prompt / expected_output / expectations）
├── references/               8 份按需读取的详细规则（每份开头标「何时读」+ 目录）
├── assets/scaffold/          起步骨架：5 页 + 共享 CSS/JS（含保留区变量与回顶按钮），七步验证全通过（带语料时）
├── assets/workbench/         计划清单 / 来源登记表 / 研究笔记 / 验证结果表 / 进度（progress.md）/ 受阻（blocked.md）模板
└── scripts/                  verify_all.sh + 4 个计分 Python 静态检查 + 1 个提示项（12d）+ 2 个真实浏览器脚本（审查 / 跨本版式比对）+ 1 个登记条目检查（独立入口，不在七步里）
```

`tools/` 里有三个跨本入口，**都不在 verify_all 的步里**：

| 脚本 | 什么时候跑 | 判什么 |
|---|---|---|
| `tools/corpus_status.py` | 想知道「全库现在什么状态」时 | 一次跑完 8 本静态层 + 站点级校验，出一张表；`--write` 写进 `03`/`04` 的受管区块，再由 `check_doc_consistency.py` 核对「表 = 实跑」 |
| `tools/check_doc_consistency.py` | 改了任何文档或脚本常量之后 | 文档 ↔ skill ↔ 脚本的共享事实是否一致（71 项） |
| `check_layout_overlap.mjs`（`tools/`） | 要判「两本并排像不像」时 | 12 条版面轴的整体重合度，`--ledger` 打印被否掉的方案台账 |

站点侧另有一个：`scripts/check_home_button_loop.py`（见 `AGENTS.md` §2）。

---

## 核心原则

- **只做手册本体**，不处理 GitHub 首页接入；最后给 `_data/handbooks.json` 新增条目建议。
- **机制统一、参数各异，但「视图的选择」必须各异。** 响应式的**做法**每本都一样：列数交给 `repeat(auto-fit, minmax(N, 1fr))` 算、轨道一律 `minmax(0,…)`、断点成表声明；断点数值与卡片 `N` 撞车不算问题（那是适配逻辑）。**算的是目录方位、目录显隐逻辑、页内大纲形态**——这三轴在渲染后重合了，两本并排就会像同一部作品的两个版本，验证项 12c 专抓它。改名、改 rem 值不算修复：12c 只看盒子几何，源码长什么样它不看。
- **和部署注入的控件留出右下角保留区**。站点会在每页固定注入「返回项目首页」按钮，同角放悬浮元素必须上下堆叠且间隙 ≥8px、`calc()` 用注入层的 `:root` 变量解析——重叠会挡住返回主页的入口，这是比配色不对更严重的问题。
- **复用工程策略，不复用视觉皮肤**——同一套工程方法应当能长出完全不同长相的手册。
- **不默认三栏对照**。八种知识模型走决策树选；三项对照有三条准入，缺一条就换模型。
- **内容要能被发现**。知识单元存在但从任何索引都找不到，等于不存在——脚本卡 95% 覆盖率，并要求编号在正文里**可见**。
- **区分事实层级**：确证 / 作中设定 / 合理推断 / 争议 / 未确证，逐句标注，不整段贴一个。
- **运行时问题只能运行时验**。Tab、焦点、滚动、图表尺寸、渲染颜色、CDN 顺序，grep 和 jsdom 都判断不了；
  焦点落点被常驻顶栏盖住多少像素，同理只能量（第 14 项）。
- **不许假 PASS**。三态口径 `PASS / FAIL / SKIP`，取值来自脚本退出码；未运行的检查一律 SKIP 并写明原因。
- **静默失效优先查**。缺 `aria-controls`、缺 `<html lang>`、只有锚点没有可见编号、JS 有函数而 HTML 没触发元素、悬浮按钮和注入按钮叠在一起——全都不报错，所以都做成了脚本检查项而不是靠人记。
- **规则要么可执行要么删掉**。检查点写成 `🔴 CHECKPOINT · 🛑 STOP`；卡点写成「触发 → 一线修复 → 兜底」；软化措辞与运行时绑定措辞在交付前扫描清零。

---

## 快速验证已有手册

```bash
cd acgn-handbook-builder-skill
bash scripts/verify_all.sh <handbook-dir> [审计报告目录] [站点仓库的 doc 目录]
```

静态层五个只依赖 Python 3 标准库，任何环境都能跑，**没有借口 SKIP**（视觉身份比对没有兄弟手册时才记 SKIP）。之后的两步「跨本版式决策比对」（12c）与「真实浏览器审查」要 Node + playwright，前者还要兄弟手册做语料（第三个参数传站点仓库的 `doc/`）；缺任一样就记 SKIP：

```bash
npm i -D playwright && npx playwright install chromium
npx playwright install-deps chromium   # 缺 libnspr4/libnss3 等系统库时需要 root
```

装不上就记 SKIP，不要写成 PASS。

## 手册正文质量的 CI 门禁

`agent-kit.yml` 只检查 `agent-kit/` 自身（文档常量与脚本对不对得上），顺手对起步骨架跑一次静态层；`deploy.yml` 只跑项目级校验。**手册正文的结构质量原本不在任何一条 CI 里**——后果是 8 本手册累计 305 条静态结构 FAIL 在无人拦阻的情况下上线：

| 缺陷 | 条数 | 真因 |
|---|---|---|
| `skip-link` | 102 | `<body>` 后没有跳过导航链接，键盘用户每页要 Tab 过整个导航 |
| `heading-h1` | 68 | 页面用 `<h2>` 起头，整页没有 h1 |
| `nav-label` | 66 | 不是缺标签，而是**同一页两个 `<nav>` 用了同一个 `aria-label`** |
| `chart-fallback` | 33 | 图表没有可识别的文字降级（含**误报**：运行时降级未被识别） |
| `heading-skip` | 32 | `h1 → h3` 跳级 |
| `bad-char` | 4 | 真实的 U+FFFD 编码损坏 |

现在由 `.github/workflows/handbook-quality.yml` 把关，硬线是**每本每层 FAIL = 0**：

```bash
# 本地等价跑法（CI 里做的就是这件事）
for hb in doc/*/; do
  python3 agent-kit/acgn-handbook-builder-skill/scripts/check_structure.py "$hb"
  python3 agent-kit/acgn-handbook-builder-skill/scripts/check_links.py "$hb"
  python3 agent-kit/acgn-handbook-builder-skill/scripts/check_float_zone.py "$hb"
  python3 agent-kit/acgn-handbook-builder-skill/scripts/check_index_coverage.py "$hb"
done
python3 agent-kit/tools/fix_legacy_a11y.py doc --all --check-baseline
```

**存量清算工具**：`agent-kit/tools/fix_legacy_a11y.py` 把能机械修的三类（skip-link / 重复 nav 标签 / 标题跳级与补 h1）自动修掉，且**幂等**（已是目标形态就不动，重复跑零写入）。它同时维护 `agent-kit/legacy-a11y-baseline.json` 作为欠账上限——清掉的可以调小，不允许新增。目前 8 本全部 0 条，所以 baseline 是空表，门禁要求**保持零**。

两条刻意的边界：

- **图表降级不注入，只识别。** 初版曾往页面插 `<div class="chart-fallback" hidden>`，静态检查立刻变绿——但那个 div 是 hidden 的，读者永远看不到，等于用一段死 HTML 骗过脚本。真实情况是 cells-at-work 本来就有运行时降级（`initMermaid().catch()` 把图隐藏并插入可读文字），是检查侧误报。修法因此落在 `check_structure.py` 的判定上，接受「静态容器 / 脚本运行时降级 / 相邻说明」三种等价形态。
- **降级标题用 `<p class="as-h3">`，不是删层级。** 把 137 页的标题树整体重排，风险和收益不成比例；而 `h1 → h3` 的跳级本身就是给屏幕阅读器的错误信号。折中方案保留视觉（`.as-h3` 给同样的字号字重），去掉错误的语义。已用 playwright 实测降级后卡片布局与字重不变。

**渲染层不进 CI**：12d 视觉身份与 `browser_audit` 依赖 playwright，CI 里装不上 chromium 时会落成 SKIP；把 SKIP 混进 PASS 会让人误判。这两步仍是本地 `verify_all.sh` 的人工步骤。

### 本 kit 自带的实测状态

```text
bash scripts/verify_all.sh assets/scaffold      → PASS 5 · FAIL 0 · SKIP 1（无语料：12c 如实记 SKIP）
   第三个参数给站点 doc/ + 装上 chromium      → PASS 6 · FAIL 0 · SKIP 0（5 页零 finding，与 7 本既有手册零撞轴）
   有 chromium 但把 node 摘掉（PATH 收窄）    → PASS 4 · FAIL 0 · SKIP 2（12c 与运行时两步如实记 SKIP）
存量 8 本静态清算（2026-12-08）                      → 305 FAIL → **0 FAIL**（结构/链接/保留区/索引覆盖四层各本为零）；auto 修复 242 条、识别式修正 63 条（含 33 条 chart-fallback 误报）、手工 30 条（promise 6 / term-backlink 3 / 重复 nav 标签 38 处 / bad-char 7 处）
清算工具幂等性（连跑两次）                       → 第二次 written=0，HTML 汇总 md5 不变
baseline 门禁负向测试（删掉 orb 的 skip-link + nav 标签）→ check-baseline exit 1（skip-link 12 > 0），修回后 exit 0
标题降级视觉核对（playwright 量 .as-h3）         → font-size 16.96px / weight 700，与降级前 h3 一致，卡片布局不变
skip-link 键盘实测（Tab 第一站）                 → 第一站即 .skip-link，聚焦后从 left:-9999px 移到 left:0 可见
右下角保留区负向测试（把回顶按钮塞进注入按钮的矩形）→ check_float_zone FAIL 1 + 浏览器审查 4 视口 FAIL，改回后双 0
注入缺陷负向测试                                → html-lang / disclosure-contract / unit-number-visible 三项检查全部命中
文档一致性自检 python3 tools/check_doc_consistency.py → 76 项通过 · 0 项不一致；临时注入 8 处漂移（矩阵项数 / 静态脚本数 / 保留区尺寸 / 12c 档位 / 顶栏修法措辞 / 编造的检查 id / 骨架变量断链 / 第 14 项旧措辞）全部被抓，回滚后归零
运行时中立扫描 + 软化措辞扫描                   → 双绿灯，零命中（含 2026-09-02 优化后复跑）
折叠控件真实交互（playwright 点按）             → 收起时 hidden+inert，展开后 aria-expanded=true，收起后焦点留在按钮
对已交付的 7 本手册实跑保留区检查               → FAIL 2（重叠）· WARN 2（无法静态判定）
12c 对已交付 7 本互比（渲染后三轴）             → nausicaa：FAIL 1（↔ maoyuu 三轴 6/6 组同）· WARN 0 · PASS 4
负向 1（逐字节复制一本手册）                    → FAIL 2 · WARN 0：与原本与 maoyuu 都 3/3
负向 2（38 个类名全加 q- 前缀）                 → 仍 FAIL：三轴 6/6 同、类名重合 0%——判据不认命名
22 / 23 对 7 本全量页                          → 22 触发 2 本（moyashimon 93.5 字 FAIL 等）· 23 触发 2 本
折叠 / 抽屉契约（playwright 逐动作）            → 开合、Esc、焦点回触发器、无 JS 可读，四步全绿
```

以上均为**确定性**验证（脚本能判的部分）。skill 的**文本质量**没有做过 paired 模型实测（改动前后的输出对比、触发准确率），本包不给自己打分；哪些是实跑得到的、哪些没有，逐条列在 `04-设计取舍与验证记录.md` 第 4 与第 5 节。
