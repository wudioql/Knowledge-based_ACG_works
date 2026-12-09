# 安装、语言策略与运行时中立性

> 首次接触本 skill 时读一遍即可。核心命题：**skill 的可分发性取决于它不绑定任何单一 agent 运行时**——被误判成「只给某一家用的」skill，会在其他 agent 解析时被直接拒装。
>
> 目录：1 三层安装法 · 2 权限与写操作边界 · 3 依赖与降级 · 4 文件放置结构 · 5 语言策略 · 6 自主组合其他 Skills 的中立约定 · 7 运行时中立性扫描 · 8 无构建链原则

---

## 1. 三层安装法

按你的环境能拿到什么，从第 ① 层往下退，退到哪一层都能用：

**① 有 skills 机制（推荐）**——把整个 `acgn-handbook-builder/` 目录复制/软链到该运行时的 skills 根：

```text
<skills-root>/acgn-handbook-builder/
```

多数兼容 Agent Skills 协议的环境支持从本地目录或 Git 仓库添加；若你的运行时用类似 `npx skills add <path-or-repo>` 的命令，直接指本目录即可。

**② 只认目录，不认协议**——把目录放在项目里任意位置，在工作区说明/系统提示里加一行：

```text
构建 ACGN 知识手册时，读取 <path>/acgn-handbook-builder/SKILL.md 并按其 Phase 执行。
```

**③ 完全没有 skill 机制**——把 `SKILL.md` 作为参考资料读进上下文；需要细节时按「资源清单」再单独喂对应 `references/*.md`。规则文件 `../../02-ACGN手册构建规则文件.md` 与本 skill 内容同源，直接贴它也能跑，只是少了脚本与骨架。

> 不要为了「装 skill」去改全局配置。三层都不需要网络、不需要包管理器、不需要写权限。

---

## 2. 权限与写操作边界

本 skill 只需要：读工作区文件、写手册目录与工作台目录、运行 `python3` / `node` 脚本。

不需要：目标仓库写权限、全局安装权限、账号系统、后端服务。

目标仓库 `https://github.com/wudioql/Knowledge-based_ACG_works` 只用于说明「手册最终放哪」和「注册表字段长什么样」；产物由维护者手动放入 `doc/<folder>/` 并在 `_data/handbooks.json` 登记。Agent 侧只输出条目建议 JSON。

---

## 3. 依赖与降级

| 层 | 依赖 | 装不上时 |
|---|---|---|
| 静态层（5 个计分脚本：结构 / 链接 / 索引 / 保留区 / 视觉来源） | 仅 Python 3 标准库 | **没有借口 SKIP**；缺 `python3` 就装 `python3` |
| 版面整体重合度（12d，提示项） | Node 18+ 与 playwright + 兄弟手册语料 | 缺浏览器或兄弟手册就记 SKIP（不是 PASS）；跑完报 DOM 版面轴重合度，**不阻断交付** |
| 运行时层一：`browser_audit.mjs`（第 13-23 项） | Node 18+ 与 playwright；首次需下载浏览器二进制 | `npx playwright install chromium`；缺系统库再 `npx playwright install-deps chromium`（需 root）；仍不行 → 第 13-23 项记 SKIP 并写进「已知限制」 |
| 运行时层二：`check_layout_similarity.mjs`（12c） | Node 18+ 与 playwright，外加兄弟手册语料目录 | 缺浏览器或缺语料 → 12c 记 SKIP。**不许退回静态解析**：静态只能证明代码是否同源，判不出视图是否雷同 |
| 手册产物 | 无 | 原生 HTML/CSS/JS，图表库走 CDN（锁小版本）+ 文字降级 |

`verify_all.sh` 是 bash 脚本：Windows 下要 WSL 或 Git Bash；两个 `.mjs` 与四个 Python 脚本本身跨平台，
必要时可以绕开 `verify_all.sh` 逐个调用，但那样汇总与三态口径要自己维护。

`browser_audit.mjs` 与 `check_layout_similarity.mjs` 会依次在「脚本所在目录 / 当前工作目录 / 手册目录及其上级」查找 `node_modules/playwright`，避免「明明装了却报没装」而被错误降级成 SKIP。把 `node_modules` 装在 skill 根目录是命中率最高的一种放法。

---

## 4. 文件放置结构

```text
acgn-handbook-builder/
├── SKILL.md                    主流程 Phase 0-6 + 边界 + 失败模式表 + 反模式黑名单
├── README.md                   安装、用法、验证、设计要点
├── test-prompts.json           12 条测试场景（典型/边界/失败）
├── evals/evals.json            11 条具名 eval（expected_output + expectations）
├── references/                 渐进披露：按 Phase 按需读取（8 个文件）
├── assets/
│   ├── scaffold/               起步骨架（5 页 + 共享 CSS/JS，验证套件全通过）
│   └── workbench/              计划清单、来源登记表、研究笔记、验证结果表、progress.md、blocked.md 模板
└── scripts/                    verify_all.sh + 5 个 Python 静态检查 + 3 个 .mjs 浏览器脚本（运行时审查 / 跨本版式比对 / 版面重合度提示项）
```

`SKILL.md` 只放「流程 + 会翻车的三件事」，细节留在 `references/`；每个 reference 开头都有「何时读取」与目录行，超过 300 行的必须有目录。这是为了**不稀释**：一次性把所有规则灌进上下文，等于没有规则。

---

## 5. 语言策略

结论：**中文正文 + 英文稳定 name + 中文 description**。

1. 使用者用中文委托，中文正文更利于阅读、审查与长期维护；
2. `name` 保持英文 slug（`acgn-handbook-builder`），便于不同运行时、路径与命令引用；
3. `description` 用中文并覆盖触发词面（ACGN/动漫/漫画/轻小说/galgame/人物志/术语表/世界观/机制拆解…），长度控制在 1024 字符内，适配多数 skill 解析器；
4. 技术术语保留英文原词（`folder`、`defer`、`focus-visible`、`inert`、`aria-current`），因为它们要直接和代码、规范条目对齐；
5. 不用全英文正文：那会降低维护者审查效率，也不符合实际委托场景。

---

## 6. 自主组合其他 Skills 的中立约定

运行时中立性同样适用于**多 Skill 协同**：

1. **允许并鼓励在运行时自主调度环境内已有的其他专业 skills**（如深度文献检索、前端审美/排版设计、数据可视化、浏览器走查等），但不得在 `SKILL.md` 里写死某一个平台专有的插件名或私有斜杠命令（否则会触发第 7 节红灯扫描）。
2. **契约写「能力角色 + 验收底线」，不写「具体商品名」**：外部 skill 产出的数据必须归档进 `source-register.md`，外部前端 skill 产出的样式必须保持零构建链纯静态并跑过 `verify_all.sh`。
3. **优雅退化**：当运行环境只装了 `acgn-handbook-builder` 这一个 skill（甚至只贴了单文件 `02`）时，Agent 依靠基础工具链照样能无阻碍走完 Phase 0–6。

---

## 7. 运行时中立性扫描

改完 `SKILL.md` / `README.md` / `references/*.md` 后跑：

```bash
# [e] / [l] 这类字符类只有一处用途：让扫描命令本身不被自己命中。改成普通写法就会永远红灯。
grep -rnE "(在 Claude Cod[e]|Claude Code ski[l]l|Claude Code 用[户]|Cursor onl[y]|Codex 中|\.claude/skills/[a-z]|/plugin instal[l]\b)" \
  SKILL.md README.md references/*.md | grep -v -e "grep -rnE" -e "scan-ok"
```

**输出为空 = 绿灯。** 命中即 P0 修掉，优先级高于任何「文笔优化」。两类行允许被排除而不是删掉清单：扫描命令自身（`grep -v "grep -rnE"`）与「引用被禁措辞本身」的行（打 `<!-- scan-ok: 理由 -->` 标记）。除此之外命中就是命中。

软化措辞同理，单独跑：

```bash
grep -rnE "(视情况而定|灵活把握|酌情|可以考[虑]|尽量保证|适[时]待)" \
  SKILL.md README.md references/*.md | grep -v "scan-ok"
```

红灯类型与改写：

| 红灯 | 危害 | 改为 |
|---|---|---|
| 单一运行时的 badge 或措辞（「在 X 里使用」「X 用户」） | 其他 agent 解析时误判「不是给我用的」，直接拒装 | 「在你的 agent 里」「任何 skills-compatible runtime」 |
| 安装命令只给某家私有路径 / 私有 CLI | 别的环境照着做会失败 | 三层安装法（自动检测 → 各运行时手动路径 → 作为参考资料读入） |
| 工作流硬编码单运行时专有工具且不给替代 | 其他运行时没这个工具 → 流程跑不通 | 写能力名 + 举例（「一个 browser automation 工具，例如 playwright」） |
| 把产品私有目录当唯一路径 | 同上 | 用 `<workspace>` / `<skills-root>` 占位 |

允许的例外（不算红灯）：frontmatter `description` 里的触发词、与本 kit 文档的互相引用、明确标注「仅某运行时优化（按需）」的补充小节、changelog 与内部脚本。

---

## 8. 无构建链原则

产物只写原生 HTML/CSS/JS：不引入打包器、不引入 npm 依赖、不引入框架——除非用户明确要求。

理由：手册要能被维护者**整目录搬进仓库**并长期离线可读。构建链会把「一个目录」变成「一次工程」，破坏 `doc/<folder>/` 的可搬运性，也会让审查从「读 HTML」变成「读构建配置」。

重复逻辑的收敛手段是 `_shared/script.js` + 自动发现 + 幂等绑定，而不是抽一个组件库。第三方库只以 CDN 形式引入，锁小版本，并保证它挂掉时正文、目录、搜索、Tab 全部照常可用。
