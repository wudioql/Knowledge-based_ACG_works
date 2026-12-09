# 项目架构文档

> 面向维护者与贡献者，阐明本仓库的第一性原理分层、数据流、构建生命周期与质量门禁体系。

---

## 1. 第一性原理分层（Three-Layer Isolation）

本仓库严格切分为互不污染的三层：

| 层级 | 核心路径 | 核心职责与不变量 |
|---|---|---|
| **手册内容层** | `doc/<folder>/` | 单本作品知识手册。**100% 物理自足**：只用相对路径，保留各手册贴合自身主题的独立「回到顶部」按钮，源码中绝不混入站点壳标签（单独拷出目录即可离线阅读）。 |
| **站点聚合层** | `_data/` · `_shared/` · `scripts/` · `index.html` | 数据驱动的门户壳与构建流水线。从 `_data/handbooks.json` 推导全站指标并生成 `index.html`；在 `build` 阶段组装纯净发布产物 `_site/` 并向 `_site/doc/` 注入统一 `#home-button`。 |
| **构建与质检工具链** | `agent-kit/` | 面向「如何高质量创作与验收手册」的独立 Agent Skill（`acgn-handbook-builder-skill/`）。零外层目录反向依赖，既可在仓内为 CI 提供静态五层门禁，也可整包拷出独立安装。 |

---

## 2. 单一真源（SSOT）数据流

仓库内消灭了一切「手工改两处」的隐式耦合，所有衍生状态均由唯一真源单向生成并由 CI 强制校验：

```text
1. 注册表与门户生成流：
   _data/handbooks.json (受 handbooks.schema.json 约束) + _data/homepage-data.json + doc/*/*.html
        └──▶ python3 scripts/project_tools.py sync
               ├── 自动刷新 doc/*/*.html 中的 ?v=<md5[:8]> 静态资源缓存指纹
               └── 幂等生成根 index.html + _data/project-metrics.json

2. 纯净站点构建与按钮注入流（消灭源码/部署双态撕裂）：
   index.html + _shared/ + doc/ (保持源码纯净，过滤 .* 隐藏基线文件)
        └──▶ python3 scripts/project_tools.py build
               └── 输出 _site/（写入 .nojekyll，仅在 _site/doc/**/*.html 注入 #home-button 并做 100% 校验）

3. 右下角悬浮区几何契约流：
   _shared/home-button.css (:root { --reserved-* })
        └──▶ check_float_zone.py (静态解析) + browser_audit.mjs (四视口实测)
               └── 确保各手册独立主题回顶按钮与站点 #home-button 同列堆叠或错位且永不碰撞

4. 外部公共 CDN 锁版流：
   _data/cdn-policy.json (echarts / mermaid / svg.js 策略)
        └──▶ python3 scripts/project_tools.py cdn {check,sync,policy}
               └── 统一锁定 cdn.jsdelivr.net + fastly.jsdelivr.net 三位具体版本号 (@x.y.z)

5. Agent 规则单向编译流：
   agent-kit/acgn-handbook-builder-skill/{SKILL.md, references/*.md}
        └──▶ python3 agent-kit/tools/build_standalone_rules.py
               └── 自动编译单文件规则包 agent-kit/02-ACGN手册构建规则文件.md
```

---

## 3. 项目级统一 CLI（`scripts/project_tools.py`）

纯 Python 3 标准库实现，无交互式 TUI 状态机，所有命令均为幂等声明式子命令：

| 命令 | 作用 |
|---|---|
| `python3 scripts/project_tools.py verify` | **默认门禁**：依次执行注册表 Schema 与文案校验、首页幂等生成校验、Markdown/HTML 本地链接检查、返回按钮真源契约与源码纯净度检查、本地 CDN 三位锁版一致性检查 |
| `python3 scripts/project_tools.py sync` | 刷新手册 HTML 中的 `?v=<md5>` 资源指纹，并重新生成 `index.html` 与 `_data/project-metrics.json` |
| `python3 scripts/project_tools.py build [--out _site]` | 先执行 `sync`，再将线上所需资产干净组装到 `_site/`（排除 `agent-kit/`、`scripts/`、`_data/` 及 `doc/*/.layout-vitals.json` 等内部工程文件），注入并校验 `#home-button` |
| `python3 scripts/project_tools.py validate` | 仅校验 `_data/handbooks.json`（含 JSON Schema 硬约束与卡片文案字数句式软区间 WARN） |
| `python3 scripts/project_tools.py cdn check [--offline]` | 检查全仓（含起步骨架）外部 JS 库版本锁定、跨源一致性，在线模式额外对比 npm 最新稳定版 |
| `python3 scripts/project_tools.py cdn sync [--dry-run]` | 按 `_data/cdn-policy.json` 将全仓 CDN 引用同步到最新满足约束的三位稳定版本号 |
| `python3 scripts/project_tools.py cdn policy [lib] [constraint]` | 查看或更新某个外部库的大版本约束（如 `latest`、`12.x`、`<13`） |

---

## 4. CI / CD 双工作流闭环

- **`.github/workflows/ci.yml`（全量质量门禁，Push & PR 触发）**：
  1. `project_tools.py verify`（站点注册表 Schema、链接、源码纯净度、CDN 锁版）；
  2. `project_tools.py build`（验证 `_site/` 构建、点文件过滤与 137 页 `#home-button` 注入 100% 成功）；
  3. 对 `doc/*/` 全部手册逐本跑满 `agent-kit` 静态五层检查（`check_structure` / `check_links` / `check_index_coverage` / `check_float_zone` / `check_identity_source`），硬性要求 **FAIL = 0**；
  4. `build_standalone_rules.py --check` + `check_doc_consistency.py`（确保文档、Skill 真源与脚本零漂移）。
- **`.github/workflows/deploy.yml`（线上发布，`main`/`master` 触发）**：
  执行 `project_tools.py verify` 与 `project_tools.py build`，仅将干净产物 `_site/` 上传至 GitHub Pages（开发脚本、审计工具链与隐藏基线不再暴露到线上站点）。
