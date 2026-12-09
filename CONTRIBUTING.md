# 贡献与维护指南

> 本文档说明新增手册、更新门户数据、同步缓存指纹与管理外部 CDN 版本的标准操作流程。

---

## 1. 新增一本手册（三步闭环）

### 第零步（可选）：使用 `agent-kit` 构建与自检手册
若使用 AI Agent 从零构建手册，直接挂载 `agent-kit/acgn-handbook-builder-skill/`（或填写 `agent-kit/01-ACGN手册构建委托模板.md` 并附上 `agent-kit/02-ACGN手册构建规则文件.md`）。

手册目录完成后，在仓库根目录跑一遍手册级完整验证：

```bash
bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<folder>
```

> 审计报告默认写入 `.agent-audits/`（已加入 `.gitignore`），不会污染 `doc/`。

### 第一步：放入独立自足的手册目录
将手册放入 `doc/<folder>/`（纯小写 ASCII `kebab-case`，至少包含 `index.html`、`_shared/style.css`、`_shared/script.js`）。
- **保持源码纯净**：不要手工往 HTML 里写 `../../_shared/home-button.{css,js}`——全站统一的返回首页按钮会在 `project_tools.py build` 组装 `_site/` 时自动注入。
- **保留独立回顶按钮并让开右下角保留区**：每本手册可按自身作品主题设计独立的「回到顶部」按钮，但位置必须避开 `_shared/home-button.css` 中 `:root { --reserved-* }` 定义的保留区（推荐同列堆叠在上方，间隔 ≥10px，由 `check_float_zone.py` 自动核验）。

### 第二步：在 `_data/handbooks.json` 追加注册条目
字段契约由 `_data/handbooks.schema.json` 校验：

```json
{
  "folder": "example-work",
  "title": "作品中文名",
  "subtitle": "主题域知识手册",
  "domains": ["natural", "applied"],
  "medium": ["manga", "anime"],
  "tags": ["核心学科A", "核心学科B", "核心学科C", "核心学科D"],
  "summary": "从作品内部线索切入真实学科体系的一句话导览，句末带句号。",
  "scale": "正传 6 卷 + 人物 / 术语 / 参考",
  "structure": "分卷主线 + 专题索引，适合按叙事推进或按学科检索。",
  "startHere": "先读总览建立框架，再进入第 1 卷。"
}
```

- **必填字段**：`folder`、`title`。
- **枚举范围**：
  - `domains`：`formal`（形式科学）、`natural`（自然科学）、`social`（社会科学）、`humanities`（人文学科）、`applied`（应用科学）、`other`。
  - `medium`：`novel`、`manga`、`anime`、`game`、`other`。
- **排版软区间**（使首页同排卡片视觉齐整，`project_tools.py validate` 越界提示 WARN）：
  `subtitle` 6–13 字无句号 · `tags` 4–6 项（单项 2–9 字，总计 12–30 字，写具体知识域名词而非笔记方法名） · `summary` 25–34 字句号收尾 · `scale` 含数字不带句号 · `structure` 27–35 字含「适合」 · `startHere` 18–32 字以「先」起头且不写 URL。

### 第三步：同步衍生文件并运行门禁校验

```bash
python3 scripts/project_tools.py sync                 # 刷新缓存指纹并更新 index.html 与 project-metrics.json
python3 agent-kit/tools/corpus_status.py --write      # 更新 04 文档中的全库实测状态表
python3 scripts/project_tools.py verify               # 运行站点级校验
python3 scripts/project_tools.py build                # 验证 _site/ 构建与返回首页按钮注入
```

---

## 2. 常见日常维护场景

### 修改了某本手册的 `_shared/style.css` 或 `script.js`
1. 若手册 HTML 使用了 `?v=<md5>` 缓存指纹，无需手工算哈希，直接运行：
   ```bash
   python3 scripts/project_tools.py sync
   ```
2. 运行该手册的结构与保留区检查，确保未引入孤儿类（`orphan-class`）、布局塌陷（`layout-vitals`）或右下角碰撞：
   ```bash
   bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<folder>
   ```
   若是有意的版面结构改版，确认无误后通过 `--write-layout-vitals` 或 `--write-orphan-baseline` 更新对应基线。

### 检查或升级外部公共 CDN 库（ECharts / Mermaid / SVG.js）
```bash
python3 scripts/project_tools.py cdn check            # 联网对比 npm 最新稳定版与本地锁版
python3 scripts/project_tools.py cdn sync --dry-run   # 预览版本同步变更
python3 scripts/project_tools.py cdn sync             # 一键同步全仓（含 agent-kit 起步骨架）三位版本号
```

### 修改了 `agent-kit/acgn-handbook-builder-skill/` 下的规则文档
`SKILL.md` 与 `references/*.md` 是唯一规则真源，改完后执行以下两条命令重新导出单文件规则并做一致性校验：
```bash
python3 agent-kit/tools/build_standalone_rules.py
python3 agent-kit/tools/check_doc_consistency.py
```
