# AGENTS.md

> 任何 agent（或换了会话的你自己）进这个仓库，**先读这一份**，再决定读别的。
> 它只有一件事要做：把「这次会话需要知道的」压成一份，省掉「翻一遍 4000 行文档 + 问人」。
> 细则仍在各文档里，本文件只做路由与硬约束，**不复制它们的正文**（复制必漂）。

---

## 1. 这是什么仓库

一个纯静态的 ACGN 知识手册站点：`doc/` 下每本手册一个目录（8 本），`index.html` 是作品索引，
`_data/handbooks.json` 是登记表，`scripts/project_tools.py` 是项目级校验与部署前注入，
`agent-kit/` 是可独立安装的「手册构建工具链」（与站点工具互不嵌套）。

手册的定位一句话：**不是剧情复述，是可检索的知识体系**——每个知识点有编号、有原作出处、
有现实解释、有可信度标签、能被索引发现、能被键盘访问。

---

## 2. 先跑这三条，再动手

```bash
python scripts/project_tools.py verify --skip-buttons   # 站点级：链接 + 注册表 + 构建
python3 agent-kit/tools/check_doc_consistency.py        # kit 级：文档 ↔ 脚本 的共享事实
bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<book>   # 单本手册
```

新加的第 4 条（2026-12）：

```bash
python3 scripts/check_home_button_loop.py .             # 按钮部署回路：一份规格散在三处
python3 agent-kit/tools/corpus_status.py                # 全库状态一张表（--write 写进受管区块）
```

**改动之前先跑一遍拿基线**，否则你分不清「本来就红的」和「你弄红的」。

---

## 3. 硬约束（违反过、有代价，所以写在这里）

| # | 约束 | 违反的代价 |
|---|---|---|
| 1 | **只做手册本体**，不改首页、CI、`_data/handbooks.json`、别的手册 | 越界后要回滚别人的东西 |
| 2 | **正文不许有施工痕迹**：TODO、验证日志、Agent 过程描述 | 交付品看起来没做完 |
| 3 | **没跑过的检查不许写 PASS**，三态 `PASS / FAIL / SKIP`，SKIP 必须写原因 | 假 PASS 比没有检查更糟 |
| 4 | **改 CSS 必须换缓存指纹**：`style.css?v=<md5 前 8 位>` | 浏览器读旧 CSS，用户看到「样式丢了」（真实发生过两次） |
| 5 | **改「首页专用」样式前先 grep 全库**：`.stat-row` 曾是 7 个章节页共用的 | 删一条规则让 7 页塌成纵向堆叠（真实事故，见 §5） |
| 6 | **别用 `git reset --hard <旧提交>` 重建历史**：`.gitignore` 会被一起回滚 | `node_modules` 179 个文件重新入库（发生过两次） |
| 7 | **不在 `doc/` 里留产物**：审计报告落 `.agent-audits/`，工作台文件落手册目录外 | 每本多一个目录 = 项目校验把它们当手册 |
| 8 | **长中文提交信息用 `write_file` + `git commit -F`** | bash heredoc 会截断（发生过一次） |

---

## 4. 改什么读什么（路由表）

| 你要动的东西 | 读这份 | 别读 |
|---|---|---|
| 写一本新手册 | `agent-kit/acgn-handbook-builder-skill/SKILL.md`（主流程） | 01-04 是给人看的委托包 |
| 改判定逻辑 / 阈值 | `agent-kit/tools/check_layout_overlap.mjs` 文件头 + `04-设计取舍与验证记录.md` §3 | validation-playbook（讲怎么用，不讲为什么这么定） |
| 加一条检查 | `agent-kit/acgn-handbook-builder-skill/references/validation-playbook.md` §3 + 同目录已有脚本的文件头 | SKILL.md |
| 修一本手册的缺陷 | 同上 + `references/failure-modes.md` 的「触发 → 一线修复 → 兜底」 | — |
| 动站点首页 / 部署 / 按钮 | `CONTRIBUTING.md` + `ARCHITECTURE.md` | agent-kit |
| 想知道「为什么不用某个方案」 | `check_layout_overlap.mjs` 的 `REJECTED` 台账（代码里，不是文档） | 任何 md |

**「为什么」写在代码里，不写在文档里**：文档会被跳过，代码每次运行都打印。
已被否掉的方案记在 `REJECTED` 台账（`node agent-kit/tools/check_layout_overlap.mjs doc --ledger`），
每条四栏：试过什么 / 为什么不可用 / 实测证据 / 替代方案。**不要重试台账里的方案。**

---

## 5. 已经踩过的坑（会静默复发的那几个）

| 坑 | 症状 | 现在有闸门吗 |
|---|---|---|
| 删掉别的页面在用的 CSS 规则 | 元素塌成纵向堆叠，静态检查全绿 | ✅ `layout-vitals`（比对元素算出来的 `display`/宽度） |
| HTML 用了样式表里不存在的 class | 页面「像纯文本」 | ✅ `orphan-class` + `.orphan-baseline` |
| 浏览器缓存旧 CSS | 用户报「样式丢了」，代码其实是对的 | ⚠ 靠 §3 第 4 条人工纪律，没有自动检查 |
| 同一事实抄三处（保留区尺寸） | 改了真源，文档仍在骗人 | ✅ `check_home_button_loop.py` |
| 判据「两两必不同」 | 逼出来的只有改数字，不是改设计 | ✅ 已换成整体重合度（见 `04` §3） |
| 一次性大改 13 个页面 | 出错时说不清是哪一步引入的 | ⚠ 纪律：先改 1 页确认方向，再铺开 |

第 5 条是这仓库最贵的教训：**判据错了比没有判据更危险**，它会让人以为已经达标。
改判据的唯一合法理由是「实测与真人观感不一致」，不是「数字不好看」。

---

## 6. 交接：换会话 / 换人怎么接

1. 读本文件（就是这里）。
2. `git log --oneline -8` 看最近做了什么，**提交信息写了「为什么」，不只是「改了什么」**。
3. 读 `agent-kit/acgn-handbook-builder-skill/assets/workbench/progress.md` 的模板说明——
   真正在做的那本手册，工作台里有它的 `progress.md`（每完成一页一行）与 `blocked.md`（有才建）。
   **从断点继续，不重做已完成页**（重做会重排编号、让已发链接失效）。
4. 不确定就**停下来问**，别猜边界：删数据、改 `_data/`、扩出委托范围这三类必须问。

---

## 7. 本文件自己的维护纪律

- 只写**会失效的事实**与**已付代价的约束**；能一句话跑出来的（阈值、项数、脚本清单）不抄进来。
- 抄进来就有责任跟改：`agent-kit/tools/check_doc_consistency.py` 会核对本文件与代码的一致性。
- 长度上限：**120 行**。超了说明你在往里面塞细则，应该挪进对应的 reference。
