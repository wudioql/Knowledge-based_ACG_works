# ACG 知识手册库

[![CI](https://github.com/wudioql/Knowledge-based_ACG_works/actions/workflows/ci.yml/badge.svg)](https://github.com/wudioql/Knowledge-based_ACG_works/actions/workflows/ci.yml)
[![Deploy](https://github.com/wudioql/Knowledge-based_ACG_works/actions/workflows/deploy.yml/badge.svg)](https://github.com/wudioql/Knowledge-based_ACG_works/actions/workflows/deploy.yml)

以 **ACGN 作品为入口、以现实学科知识为主轴** 的纯前端静态知识手册集合。

每本手册不是剧情复述，而是**可检索、可溯源、无障碍可达的知识体系**：每个知识单元具备稳定编号、原作出处、现实学科原理、五档可信度标签与离线文字降级。

---

## 快速预览与开发

```bash
# 1. 本地源码态直接预览（无构建依赖）
python3 -m http.server 8080

# 2. 执行项目级统一校验（注册表 Schema + 首页生成 + 本地链接 + 按钮契约 + CDN 锁版）
python3 scripts/project_tools.py verify

# 3. 组装干净的线上发布目录 _site/（自动注入全站返回首页按钮并过滤内部基线文件）
python3 scripts/project_tools.py build
```

---

## 仓库目录概览

```text
.
├── index.html                        # 由 _data/ 自动生成的站点首页
├── _data/
│   ├── handbooks.json                # 手册注册表（唯一接入入口）
│   ├── handbooks.schema.json         # 注册表 JSON Schema 契约
│   ├── homepage-data.json            # 首页区块、领域分类与公共文案
│   ├── project-metrics.json          # 自动生成的全站统计摘要
│   └── cdn-policy.json               # 外部公共 CDN 库大版本策略
├── _shared/
│   ├── homepage.{css,js}             # 站点首页样式与筛选交互
│   └── home-button.{css,js}          # 站点统一返回首页按钮（构建 _site/ 时注入，含 --reserved-* 真源）
├── doc/<folder>/                     # 各作品独立手册（100% 目录自足，保留各作品独立主题回顶按钮）
├── scripts/
│   ├── project_tools.py              # 项目级声明式 CLI（sync / verify / build / cdn）
│   └── project_tools_lib/            # 内部功能模块（标准库实现，零第三方依赖）
├── agent-kit/                        # ACGN 手册构建 Agent Skill 与质量门禁工具链
└── .github/workflows/
    ├── ci.yml                        # 统一质量门禁（站点校验 + _site 构建 + 8 本静态五层 + Kit 自检）
    └── deploy.yml                    # 构建 _site/ 并发布至 GitHub Pages
```

---

## 文档导航

- **架构设计与数据流**：[ARCHITECTURE.md](./ARCHITECTURE.md)
- **新增手册与日常维护指南**：[CONTRIBUTING.md](./CONTRIBUTING.md)
- **Agent 会话路由与硬约束**：[AGENTS.md](./AGENTS.md)
- **Agent 手册构建工具链**：[agent-kit/README.md](./agent-kit/README.md)
