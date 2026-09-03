# 参考来源登记表

> 工作台文件，不进入手册目录。**查到一条就登记一条**，不要等写完再补。
> 字段含义见 `references/research-and-sources.md` 第 3 节。

## 可信度分档

```text
official       官方 / 原作 / 出版社 / 制作方 / 监修者
authoritative  学术 / 机构 / 档案 / 标准
reference      百科 / 工具书 / 数据库
commentary     访谈 / 新闻 / 署名评论
orientation    粉丝整理 / 二创解析 —— 只作线索，不作依据
unverified     未确证 —— 不得写成事实
```

## 登记表

| id | title | url | type | reliability | useful_for | local_cache | notes |
|---|---|---|---|---|---|---|---|
| S-001 | | | official | official | | | |
| S-002 | | | textbook | authoritative | | | |
| S-003 | | | fanwiki | orientation | | — | 仅线索 |

`useful_for` 必须具体到页面与单元编号（如 `chapter-01.html#m-014`），不写「参考用」。

## 未解决 / 待确认

| 问题 | 已查过什么 | 当前处理 |
|---|---|---|
| 例：某数值官方未给出 | S-002、S-005 均无 | 标 `合理推断`，正文写明推断依据 |

## 抓取异常记录

区分「本环境限流」与「链接确实失效」——见 `references/research-and-sources.md` 第 6 节。

| url | 状态码 | 响应体特征 | 归档站快照 | 判定 |
|---|---|---|---|---|
| | 403 | 限流提示页 | 有 | 本环境限流，保留原链接 |
