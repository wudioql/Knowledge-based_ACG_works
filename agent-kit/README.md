# ACGN 手册 Agent 委托包

把「给 Agent 做一个新 ACGN 知识手册」标准化，并且**把规则变成能跑的东西**：填一份很短的作品需求，或直接调 skill，Agent 就会研究、推断、先给计划、等你确认，再搭骨架、逐页填内容、跑六步验证、给出注册条目建议。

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

Skill 会自动研究、推断覆盖范围与知识模型与视觉主题，产出计划后**停下等你确认**，确认后搭骨架、逐页填内容、跑六步验证、给出注册条目建议。它自带验证脚本与起步骨架，`01`-`03` 里的规则都已内建。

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
| `02-ACGN手册构建规则文件.md` | 给 Agent 的通用规则：边界、研究、架构、译名、视觉、前端、可访问性、图表、验证（25 项矩阵）、交付、反模式黑名单，**含「规则 ↔ skill ↔ 脚本检查项」映射** | 每次委托都附上 |
| `03-ACGN手册构建经验总结.md` | 13 节可执行检查点，每条尽量给「怎么测」，并标出对应脚本 | 复杂手册或审查阶段附上 |
| `04-设计取舍与验证记录.md` | 四份产物怎么分工、每条规则落在哪一层、明确不做的事、实跑数字、已知限制 | 想知道「为什么是这一套」时读 |
| `acgn-handbook-builder-skill/` | 可安装的 Agent Skill：规则的可执行版本（脚本 + 骨架 + 模板 + evals） | 直接调用 |
| `tools/check_doc_consistency.py` | kit 自检：`01`-`04` ↔ skill ↔ 脚本的共享事实一致性（22 项断言，零依赖） | 改完任何一侧之后跑一遍 |

---

## Skill 目录一览

```text
acgn-handbook-builder-skill/
├── SKILL.md                  主流程 Phase 0-6 + 边界（含右下角保留区）+ 失败模式表 + 21 条反模式黑名单 + 交付前两道扫描
├── README.md                 安装、用法、六步验证说明、改完 skill 怎么自测
├── test-prompts.json         11 个测试场景（典型 / 边界 / 失败，含两个越界场景、既有手册扫描与拷贝血缘各一个）
├── evals/evals.json          9 条具名 eval（id / prompt / expected_output / expectations）
├── references/               8 份按需读取的详细规则（每份开头标「何时读」+ 目录）
├── assets/scaffold/          起步骨架：5 页 + 共享 CSS/JS（含保留区变量与回顶按钮），六步验证全通过（带语料时）
├── assets/workbench/         计划清单 / 来源登记表 / 研究笔记 / 验证结果表模板
└── scripts/                  verify_all.sh + 4 个 Python 静态检查 + 2 个真实浏览器脚本（审查 / 跨本版式比对）+ 1 个登记条目检查（独立入口，不在六步里）
```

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

前四步只依赖 Python 3 标准库，任何环境都能跑，**没有借口 SKIP**。第五步「跨本版式决策比对」（12c）要两样东西：Node + playwright，以及兄弟手册做语料（第三个参数传站点仓库的 `doc/`）；缺任一样就记 SKIP。第六步同样需要 Node + playwright：

```bash
npm i -D playwright && npx playwright install chromium
npx playwright install-deps chromium   # 缺 libnspr4/libnss3 等系统库时需要 root
```

装不上就记 SKIP，不要写成 PASS。

### 本 kit 自带的实测状态

```text
bash scripts/verify_all.sh assets/scaffold      → PASS 5 · FAIL 0 · SKIP 1（无语料：12c 如实记 SKIP）
   第三个参数给站点 doc/ + 装上 chromium      → PASS 6 · FAIL 0 · SKIP 0（5 页零 finding，与 7 本既有手册零撞轴）
   有 chromium 但把 node 摘掉（PATH 收窄）    → PASS 4 · FAIL 0 · SKIP 2（12c 与运行时两步如实记 SKIP）
右下角保留区负向测试（把回顶按钮塞进注入按钮的矩形）→ check_float_zone FAIL 1 + 浏览器审查 4 视口 FAIL，改回后双 0
注入缺陷负向测试                                → html-lang / disclosure-contract / unit-number-visible 三项检查全部命中
文档一致性自检 python3 tools/check_doc_consistency.py → 38 项通过 · 0 项不一致；临时注入 8 处漂移（矩阵项数 / 静态脚本数 / 保留区尺寸 / 12c 档位 / 顶栏修法措辞 / 编造的检查 id / 骨架变量断链 / 第 14 项旧措辞）全部被抓，回滚后归零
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
