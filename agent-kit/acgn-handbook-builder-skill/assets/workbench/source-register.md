# 参考来源登记表（贯穿 Phase 1 初步侦察 → Phase 4 分批深研）

> 工作台文件，永不进入手册目录。**Phase 1 第一分钟就启用，查到一条立即登记一条**，严禁等写完再回头补。
> 字段规范见 `references/research-and-sources.md` 第 3 节。

## 可信度分档

```text
official       官方 / 原作 / 出版社 / 制作方 / 监修者
authoritative  学术论文 / 教科书 / 权威机构 / 档案馆 / 标准
reference      专业百科 / 工具书 / 数据库
commentary     访谈 / 新闻 / 署名评论
orientation    粉丝整理 / 二创解析 —— 只作定位线索，不作事实依据
unverified     未确证 —— 不得写成事实
```

## 来源总表

| id | stage | title | url | type | reliability | useful_for | local_cache | notes |
|---|---|---|---|---|---|---|---|---|
| S-001 | recon | | | official | official | 全局译名 / 监修核实 | | |
| S-002 | recon | | | textbook | authoritative | 样例单元 → chapter-01.html#m-001 | | |
| S-003 | recon | | | fanwiki | orientation | 分卷目录线索 | — | 仅定位话数 |
| S-004 | deep | | | paper | authoritative | chapter-01.html#m-004 | | Phase 4 按章深研补充 |

- `stage`：`recon`（CHECKPOINT 前初步侦察入库） / `deep`（CHECKPOINT 后按章深度研究入库）。
- `useful_for`：Phase 1 可先填模块级用途（如 `全局译名`、`分卷框架`）；Phase 4 落进具体章节时**必须精确回填到页面与单元编号**（如 `chapter-01.html#m-014`），绝不写笼统的「参考用」。

## 未解决 / 待确认事实点

| 问题 | 已查过什么 | 当前处理 |
|---|---|---|
| 例：某反应温度原作未明写 | S-002、S-004 均无原作对应值 | 标 `合理推断`，正文写明现实标准条件与推断依据 |

## 抓取异常记录（区分环境限流 vs 链接真失效）

| url | 状态码 | 响应体特征 | 归档站快照 | 判定 |
|---|---|---|---|---|
| | 403 | 限流提示页 | 有 | 本环境限流，保留原链接并在交付说明提示复核 |
