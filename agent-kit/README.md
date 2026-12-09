# ACGN 手册 Agent 构建工具链（`agent-kit`）

把「给一部 ACGN 作品制作纯前端静态知识手册」从一次性即兴写作，沉淀为**单一真源（SSOT）+ 可执行检查套件**的标准化工程流水线。

目标仓库：`https://github.com/wudioql/Knowledge-based_ACG_works`。新手册最终放入 `doc/<folder>/` 并登记进 `_data/handbooks.json`；Agent 执行期间只产出手册目录本体与注册条目建议 JSON。

---

## 两条使用路径（同源零漂移）

### 路径 A：直接加载 Skill（推荐）
将 `acgn-handbook-builder-skill/` 挂载或软链到你的 Agent 运行时后，只需一句话：

```text
使用 acgn-handbook-builder，帮我写《作品名》的知识手册。
```

Skill 会自动完成调研、推断覆盖范围与知识模型、拟定视觉身份来源（`THEME-SOURCE`）与「我替用户拍的板」四列表，在 `🔴 CHECKPOINT · 🛑 STOP` 停下等你确认；确认后再搭骨架、逐页写作、运行八步验证并输出三态结果表。

### 路径 B：纯对话委托（无 Skill 挂载机制时）
填好 `01-ACGN手册构建委托模板.md` 中的任一档表单，连同自动编译的单文件规则包 `02-ACGN手册构建规则文件.md` 一起发给 Agent。

> **单一真源保证**：`acgn-handbook-builder-skill/`（`SKILL.md` + `references/*.md`）是唯一规则真源，`02-ACGN手册构建规则文件.md` 由 `tools/build_standalone_rules.py` 自动编译导出，CI 强制校验零手工双写漂移。

---

## 目录全景

```text
agent-kit/
├── README.md                         本说明文档
├── 01-ACGN手册构建委托模板.md        面向人类的三档轻量委托表单（极简 / 标准 / 结构化 YAML）
├── 02-ACGN手册构建规则文件.md        [自动编译产物] 单文件完整规则包（勿手改，供纯对话环境直接粘贴）
├── 04-架构演进与工程决策录.md        核心架构决策（ADR-01..07）+ 脚本自动生成的全库实测状态表
├── acgn-handbook-builder-skill/      [唯一真源] 可 100% 独立拷贝安装的 Agent Skill
│   ├── SKILL.md                      主流程 Phase 0–6、边界、过程纪律与反模式黑名单
│   ├── README.md                     Skill 独立安装、依赖与验证说明
│   ├── references/                   8 份按阶段渐进披露的细则文档
│   ├── assets/scaffold/              5 页起步骨架 + 共享 CSS/JS（验证套件全通过）
│   ├── assets/workbench/             计划清单、来源登记、研究笔记、验证报告、progress/blocked 模板
│   ├── scripts/                      自包含验证套件（verify_all.sh + 5 个 Python 静态检查 + 3 个 .mjs 浏览器检查）
│   ├── evals/evals.json              11 条具名评测用例
│   └── test-prompts.json             13 条端到端场景提示词
└── tools/                            仓库级维护辅助脚本（不随单本手册分发）
    ├── build_standalone_rules.py     从 Skill 真源编译生成/校验 `02-ACGN手册构建规则文件.md`
    ├── check_doc_consistency.py      跨文档、Skill、Schema 与脚本的契约一致性自检
    └── corpus_status.py              一键跑完 8 本手册静态五层 + 站点校验，刷新 `04` 受管状态表
```

---

## 常用命令

```bash
# 1. 验证单本手册（静态 5 层无条件执行 + 浏览器 3 项有 Chromium 即跑、缺则如实记 SKIP）
bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<folder>

# 2. 修改 SKILL.md 或 references/*.md 后，重新编译单文件规则 02
python3 agent-kit/tools/build_standalone_rules.py

# 3. 刷新全库 8 本手册实测状态表（写入 04-架构演进与工程决策录.md 受管区块）
python3 agent-kit/tools/corpus_status.py --write

# 4. 运行 kit 契约一致性自检（单文件规则同步 + 引用路径 + YAML 键集 + 保留区真源 + 扫描红灯）
python3 agent-kit/tools/check_doc_consistency.py
```
