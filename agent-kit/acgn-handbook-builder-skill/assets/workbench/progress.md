# 进度记录（`<folder>-build/progress.md`）

> 工作台文件，**永不进手册目录**。作用是「会话外记忆」：换会话、被截断、换人接手时先读这一份，别重做。
> 每完成一页 / 一个知识单元就追加一行，不要攒到最后补——补出来的进度表和真实过程对不上。
> 交付前把本文件与 `blocked.md` 一起留在工作台；手册目录里出现它们就是交付事故。

---

## 用法

- **一行一件事**：时间 · 做了什么 · 动了哪些文件 · 结果（PASS / FAIL / SKIP + 数字）。
- 结果不许写「基本完成」「应该没问题」——写不出数字，就写「仅做了 X，未验证 Y」。
- 断点续做时：先读最近三行，再从最后一个「已完成」的页面之后继续。
- 已完成的页面**不重做**。要改就写清楚「改哪一处、为什么」，不要重写整页——编号会重排、已发链接会失效。

---

## 记录

| # | 时间 | 做了什么 | 动了哪些文件 | 结果 |
|---|---|---|---|---|
| 1 | | Phase 1 研究 | `source-register.md`、`research-cache/` | 登记 11 条来源 · 官方 3 / 权威 4 |
| 2 | | Phase 2 计划 | `01-plan-checklist.md` | 停在 CHECKPOINT，等确认 |
| 3 | | Phase 3 骨架 | `<folder>/` 全部文件 | `check_structure` PASS · `check_links` PASS |
| 4 | | `chapter-01.html` 内容 | `<folder>/chapter-01.html` | 12 个单元 · 待跑 `check_index_coverage` |
| 5 | | | | |

---

## 验证记录（只贴结论与数字，报告全文在 `audits/`）

| 时间 | 命令 | PASS / FAIL / SKIP | 备注 |
|---|---|---|---|
| | `bash scripts/verify_all.sh <folder>` | | |
