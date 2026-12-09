# AGENTS.md

> 任何 Agent（或跨会话续做的你自己）进入本仓库时**先读本文件**。
> 本文件只做**架构边界、高频命令与血泪硬约束路由**，不重复抄写细则（细则唯一真源在 `agent-kit/acgn-handbook-builder-skill/`）。

---

## 1. 仓库定位与三层边界

纯静态 ACGN 知识手册库（不是剧情复述，而是带稳定编号、原作出处、现实学科原理与五档可信度标签的知识体系）：
- **`doc/<folder>/`（手册内容层）**：8 本独立自足的作品手册。**源码保持 100% 纯净**（保留各手册独立主题回顶按钮，绝不写入 `../../_shared/home-button.*` 标签）。
- **`_data/` · `_shared/` · `scripts/`（站点聚合与构建层）**：`_data/handbooks.json` 为注册表真源；`project_tools.py build` 组装干净的 `_site/` 并仅在 `_site/doc/` 构建产物中注入全站返回首页按钮 `#home-button`。
- **`agent-kit/`（手册构建 Skill 与质检层）**：`acgn-handbook-builder-skill/` 为唯一规则真源（SSOT）且目录 100% 自包含；`02-ACGN手册构建规则文件.md` 由脚本自动编译生成，**严禁手改 `02`**。

---

## 2. 动手前先跑基线命令

```bash
python3 scripts/project_tools.py verify                 # 站点级：Schema + 首页 + 链接 + 源码纯净 + CDN 锁版
python3 scripts/project_tools.py build                  # 构建级：生成 _site/ 并核验 137 页 #home-button 注入
python3 agent-kit/tools/check_doc_consistency.py        # Kit 级：SSOT 单文件同步 + 文档/脚本/保留区契约一致性
python3 agent-kit/tools/corpus_status.py                # 全库级：8 本手册静态五层汇总表（加 --write 更新 04）
bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<folder>  # 单本手册完整验证
```

---

## 3. 不可违反的硬约束

| # | 硬约束 | 根因与防线 |
|---|---|---|
| 1 | **单本手册委托只改手册本体**，不擅改根首页、CI、`_data/handbooks.json` 或兄弟手册 | 除非用户明确要求仓库级维护；交付手册时只输出注册表 JSON 建议 |
| 2 | **未运行的检查绝不写 `PASS`**，严格执行 `PASS / FAIL / SKIP` 三态 | 无浏览器时运行时项必须记 `SKIP` 并写入「已知限制」 |
| 3 | **改手册 CSS/JS 后运行 `project_tools.py sync`** 自动刷新 `?v=<md5>` 指纹 | 防止浏览器强缓存导致线上「样式丢失」（由 `cache-fingerprint` 门禁把关） |
| 4 | **删改共用 CSS 类前先全本搜索并跑 `check_structure.py`** | 防止首页改版误删章节页共用的 `.stat-row` 导致多页塌陷（由 `orphan-class` + `layout-vitals` 把关） |
| 5 | **各手册独立回顶按钮必须避开右下角 `#home-button` 保留区** | 几何真源唯一在 `_shared/home-button.css` 的 `--reserved-*`（由 `check_float_zone.py` 把关） |
| 6 | **改规则只改 `acgn-handbook-builder-skill/`，随后跑 `build_standalone_rules.py`** | 消灭手工双写漂移（CI 跑 `--check` 阻断手改 `02`） |
| 7 | **不在 `doc/` 内遗留任何工作台或审计产物** | 审计默认落 `.agent-audits/`，发布构建 `_site/` 自动剔除隐藏点文件 |

---

## 4. 按任务路由阅读

| 任务类型 | 必读入口 |
|---|---|
| 新建 / 续做 / 审查单本手册 | `agent-kit/acgn-handbook-builder-skill/SKILL.md`（按 Phase 渐进按需读取 `references/*.md`） |
| 续做中断的手册任务 | 先读工作台 `progress.md` 与 `01-plan-checklist.md`，从断点继续，严禁重做已完成页 |
| 修改反同质化 / 版面比对逻辑 | `agent-kit/acgn-handbook-builder-skill/scripts/check_layout_overlap.mjs` 顶部的 `REJECTED` 废弃方案台账 + `agent-kit/04-架构演进与工程决策录.md` |
| 站点注册表 / 构建部署 / CDN 策略 | `ARCHITECTURE.md` + `CONTRIBUTING.md` |
