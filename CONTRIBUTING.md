# 贡献与维护指南
> 本文档只描述当前仓库真正需要的通用维护流程，不展开任何具体手册内容细节。
---
## 1. 适用范围
当前仓库的维护重点是：
1. **项目首页**
2. **项目级操作优化**
3. **新增手册的低成本接入**
默认原则：
- **不主动改动各手册内部内容**
- **不要求各手册统一改造成相同结构**
- **不要求新增手册手动接入复杂项目级组件**
如果你要修改的是：
- 首页
- `_data/` 数据源
- 生成脚本
- 部署工作流
- 项目级文档
那么这份文档适用。
如果你准备修改的是某个具体手册内部页面，请先确认那确实是必要行为，而不是项目级问题。
---
## 2. 新增手册的最简流程
### 第零步（可选）：委托与规则从 `agent-kit/` 取
如果这本手册是让 Agent 从零生成的，先从 `agent-kit/` 取三样东西：委托模板（`agent-kit/01-ACGN手册构建委托模板.md`）、规则文件（`agent-kit/02-ACGN手册构建规则文件.md`，可整份贴进对话）、可独立安装的 skill（`agent-kit/acgn-handbook-builder-skill/`）。
新手册的交付前验证建议直接跑 kit 的六步（在项目根目录，后两个参数都可以省）：
```bash
bash agent-kit/acgn-handbook-builder-skill/scripts/verify_all.sh doc/<folder>
```
它判的是手册内部质量：结构、链接、索引覆盖、右下角保留区、与兄弟手册的渲染态版式比对、真实浏览器运行时项。报告落 `.agent-audits/`，不写进 `doc/`。
两套工具互不嵌套：`agent-kit` 不调用 `project_tools.py`，项目工具也不读 `agent-kit/`；仓库级门槛仍是下面第三步的 `python scripts/project_tools.py verify`。
### 第一步：放入手册目录
把新手册放到：
```text
doc/<folder>/
```
并确保至少存在：
```text
doc/<folder>/index.html
```
### 第二步：登记到 `_data/handbooks.json`
最低可用写法：
```json
{
  "folder": "new-work-folder",
  "title": "新作品名"
}
```
### 第三步：同步返回首页按钮并执行项目级校验
```bash
python scripts/project_tools.py inject-home-buttons
python scripts/project_tools.py verify
```
如果你想明确进入交互式菜单，而不是依赖环境判断，推荐使用：
```bash
python scripts/project_tools.py menu
```
其中：
- `inject-home-buttons`：把统一返回首页按钮写入所有手册页面源码
- 默认的 `project_tools.py`：在终端环境下会进入交互菜单
- 菜单中的新增 / 编辑 / 删除手册登记支持分组表单引导；编辑前会先打印当前登记信息预览，删除前也会先打印预览，再解释字段用途并提供 `domains` / `medium` 等输入示例
- 仅在实际保存变更后，才会按当前按钮注入态询问是否执行后续推荐校验（取消或未改动字段时不追问）
- 每次操作结束后会先停在结果页，等你按回车再返回菜单，避免结果被完整菜单马上顶到上方
- 主菜单收束为「常用快捷操作（1 源码态常规校验 · 2 同步按钮并总校验） / 分类管理子菜单（3 手册登记管理 · 4 CDN 库管理 · 5 校验与构建 · 6 返回首页按钮） / 其它（7 帮助与速查 · 0 退出）」，顶部紧凑展示手册、按钮与本地 CDN 状态
- 菜单提供"帮助 / 示例速查"入口，可随时查看推荐写法与工作流
- 如需跳过菜单，显式写成 `python scripts/project_tools.py verify --skip-buttons`（源码态常规校验）或 `python scripts/project_tools.py verify`（含返回按钮检查）
### 第四步：本地检查后提交
建议至少检查：
- 首页是否生成成功
- 新作品是否出现在作品索引中
- 新作品入口是否正确
---
## 3. 手册注册字段字典
这一节可以把 `_data/handbooks.json` 理解成一个很轻量的"项目级注册接口"。
### 3.1 字段总表
| 字段 | 类型 | 是否必填 | 首页 / 工具中的用途 | 缺失时行为 | 建议 |
|---|---|---:|---|---|---|
| `folder` | `string` | 是 | 对应 `doc/<folder>/` 目录；也是默认入口路径的一部分 | 校验失败 | 必须与目录名一致 |
| `title` | `string` | 是 | 首页作品卡片主标题 | 校验失败 | 保持简洁稳定 |
| `subtitle` | `string` | 否 | 首页卡片副标题 | 回落到通用默认值 | 推荐填写 |
| `domains` | `string[]` | 否 | 知识地图归类、领域筛选、统计 | 回落到 `uncategorized / 待归类` | 推荐使用数组 |
| `medium` | `string[]` | 否 | 媒介筛选、统计 | 回落到 `other / 其他` | 推荐使用数组 |
| `tags` | `string[]` | 否 | 首页卡片标签提示 | 仅显示更少标签 | 推荐填写 3–6 个核心标签 |
| `summary` | `string` | 否 | 首页卡片摘要 | 回落到通用说明 | 推荐填写一句话概述 |
| `scale` | `string` | 否 | 卡片中的"规模"说明 | 按页面统计自动推导 | 只有想手动覆盖时再填 |
| `structure` | `string` | 否 | 卡片中的"结构亮点"说明 | 按目录结构自动推导 | 只有想手动覆盖时再填 |
| `startHere` | `string` | 否 | 卡片中的"从这里开始"阅读建议 | 自动生成通用引导文案 | 推荐填写 |
| `href` | `string` | 否 | 覆盖作品卡片入口地址 | 默认使用 `doc/<folder>/index.html` | 仅在默认入口不合适时填写 |
| `cta` | `string` | 否 | 覆盖卡片底部入口文案 | 自动生成"进入《标题》手册" | 仅在默认文案不合适时填写 |
| `domainLabel` | `string` | 否 | 保留字段 | 当前首页未直接使用 | 一般不要填写 |
### 3.2 字段分层理解
#### 必填字段
- `folder`
- `title`
#### 常用推荐字段
- `subtitle`
- `domains`
- `medium`
- `tags`
- `summary`
- `startHere`
#### 自动推导 / 可覆盖字段
- `scale`
- `structure`
- `href`
- `cta`
#### 保留字段
- `domainLabel`
### 3.3 最小示例
```json
{
  "folder": "new-work-folder",
  "title": "新作品名"
}
```
### 3.4 常用增强示例
```json
{
  "folder": "new-work-folder",
  "title": "新作品名",
  "subtitle": "知识手册",
  "domains": ["natural", "applied"],
  "medium": ["manga", "anime"],
  "tags": ["示例标签 A", "示例标签 B"],
  "summary": "一句话说明该手册通向什么知识方向。",
  "scale": "共 12 个页面",
  "structure": "按主题整理 + 辅助页",
  "startHere": "先从手册首页总览开始。"
}
```
---
## 4. `domain` 与 `medium` 的建议值
### `domains`
当前首页按「学术领域大纲」组织知识领域，并额外提供 `other / 其他` 作为兜底分类。可用值包括：
- `formal`：形式科学
- `natural`：自然科学
- `social`：社会科学
- `humanities`：人文学科和艺术
- `applied`：应用科学与职业
- `other`：其他
推荐写成数组，例如：
```json
"domains": ["natural", "applied"]
```
如果不填写：
- 首页仍可生成
- 作品仍会进入索引
- 会自动落到"待归类"兜底分组中
### `medium`
当前首页把媒介统一收敛为四类：
- `novel`
- `manga`
- `anime`
- `game`
推荐写成数组，例如：
```json
"medium": ["manga"]
```
或：
```json
"medium": ["novel", "manga", "anime"]
```
---
## 5. 首页维护流程
### 5.1 首页文案与区块配置
维护文件：
- `_data/homepage-data.json`
适合修改的内容：
- Hero 文案
- 区块标题
- 知识领域说明
- 阅读路径
- 方法说明
- 页脚说明
### 5.2 手册列表与首页作品卡
维护文件：
- `_data/handbooks.json`
适合修改的内容：
- 新增手册
- 调整作品标题与摘要
- 补充 tags / summary / startHere 等字段
### 5.3 一次执行项目级校验与首页生成
```bash
python scripts/project_tools.py
```
在终端环境下它会打开交互式菜单；如果你想直接执行总校验，也可以显式写：
```bash
python scripts/project_tools.py verify
```
生成结果：
- `index.html`
- `_data/project-metrics.json`
如果你只想单独执行某一步，也可以分别运行：
```bash
python scripts/project_tools.py validate
python scripts/project_tools.py generate
python scripts/project_tools.py verify --skip-buttons
python scripts/project_tools.py check-home-buttons        # 问题较多时按手册汇总；加 --verbose 展开逐页
python scripts/project_tools.py check-links
python scripts/project_tools.py strip-home-buttons
python scripts/project_tools.py add-handbook
python scripts/project_tools.py edit-handbook
python scripts/project_tools.py remove-handbook
python scripts/project_tools.py manage-cdn
python scripts/project_tools.py manage-cdn check
python scripts/project_tools.py manage-cdn sync --dry-run
```
> 一般不要手改生成后的 `index.html`，优先回到数据源或生成器修改。
---
## 6. 返回首页按钮规则
所有 `doc/` 下的 HTML 页面都应带有统一的返回首页按钮，但当前约定是：
- **按钮标签可以先由本地工具统一写入源码**
- **CI 部署前会再次执行幂等注入，再校验按钮状态**
推荐本地同步命令：
```bash
python scripts/project_tools.py inject-home-buttons
```
如需恢复手册"未注入的初始状态"，可执行：
```bash
python scripts/project_tools.py strip-home-buttons
```
因此：
- 不要手工逐页维护这个按钮
- 不要给不同手册做不同版本的返回首页按钮
- 不要在手册内部复制项目级按钮逻辑
统一来源仍然是：
- `_shared/home-button.css`
- `_shared/home-button.js`
- `scripts/project_tools.py`
当前策略是：
- 本地可先注入到源码中，便于预览最终效果
- CI 部署前会再次执行注入
- 因为注入逻辑是幂等的，重复执行不会导致按钮标签不断叠加
### 6.1 保留区参数是单点事实，别再抄第二份
「右下角保留区」的数值**只写在 `_shared/home-button.css` 顶部的 `:root { --reserved-* }` 里**。
`check_float_zone.py` 直接解析这份 CSS，不再维护自己的常量表；其余文档一律只写「见
`_shared/home-button.css` 的 `--reserved-*`」，**不写十进制**。

所以改这一处就是全部：改完跑一遍 kit 自检。它会做三件事——
（1）核对文档之间的提法是否一致；（2）核对真源 CSS 仍能被解析；
（3）**反向断言**：文档里如果又出现 `5.5rem / 4.5rem / 88px / 48×48` 这类抄写，直接报红。

```bash
python3 agent-kit/tools/check_doc_consistency.py
```

同一份规格被抄成三处的另一种：**按钮的保留区尺寸**。真源仍是 `_shared/home-button.css`，
但注入脚本与规则文件里都提到它。改真源的同时要改派生区间（如 `bottom 88–136px`），
漏改不会报错——按钮只是压住别的东西。这条现在有闸门：

```bash
python3 scripts/check_home_button_loop.py .
```

想知道「8 本现在什么状态」，不要逐本手跑再手抄进对话（抄过就会漂）：

```bash
python3 agent-kit/tools/corpus_status.py           # 出一张表
python3 agent-kit/tools/corpus_status.py --write   # 写进 03/04 的受管区块，CI 会核对表 = 实跑
```
---
## 7. CDN 外部库管理

项目中部分手册通过 CDN 引入了外部 JS 库（ECharts、Mermaid、SVG.js），集中声明在各手册的 `_shared/script.js`（以及默认同步维护的 `agent-kit` 起步骨架 `_shared/script.js`）中。大版本策略持久化在 `_data/cdn-policy.json`（支持 `latest`、`11` / `11.x`、`<12`、`<=11`），写入代码时始终解析为满足策略的最新三位稳定版（`x.y.z`）。

### 交互式管理（推荐）

在主菜单选择 **4（CDN 库管理）**，或直接运行：

```bash
python scripts/project_tools.py manage-cdn
```

子菜单内支持版本检查、可达性探测、全量/单库同步（均先预览后确认）、大版本策略修改以及仅修复异常引用；全部符合策略且无异常时不会重复提示更新。

### 常用子命令

```bash
# 检查版本状态（可选 --lib mermaid / --probe / --strict / --ignore-policy / --exclude-scaffold）
python scripts/project_tools.py manage-cdn check

# 查看或修改单库大版本策略
python scripts/project_tools.py manage-cdn policy
python scripts/project_tools.py manage-cdn policy set mermaid "<12" --reason "保持 11.x 视觉"

# 按策略同步（先预览，确认后执行；支持 --lib / --constraint "<12" / --no-probe）
python scripts/project_tools.py manage-cdn sync --dry-run
python scripts/project_tools.py manage-cdn sync

# 仅修复跨源版本不一致与 404 死链（不顺带升降级）
python scripts/project_tools.py manage-cdn fix --dry-run
```

> 兼容提示：旧命令 `check-cdn-versions` 与 `update-cdn-versions` 仍保留作为 `manage-cdn check` / `manage-cdn sync` 的别名，并支持相同的筛选参数。

### 注意事项

- 同步前建议先 `--dry-run` 预览变更（默认会做 Range GET 可达性探测，受限网络可加 `--no-probe`）
- 跨大版本升级（如 ECharts 5→6、Mermaid 11→12）可能存在默认行为或视觉变化；Mermaid 12.x 已在各手册 `mermaid.initialize()` 中显式锁定 `layout: 'dagre'`、`look: 'classic'` 与 `flowchart: { minNodeWidth: 0, wrappingWidth: 200 }`
- 如需暂缓某个库的大版本升级，建议通过 `manage-cdn policy set` 在 `_data/cdn-policy.json` 中记录约束与原因备注
- 该工具仅处理 CDN 链接替换与策略管理，不修改各手册内部的 JS 业务调用代码
---
## 8. 提交前最低检查
### 如果你改了首页数据
请检查：
- [ ] `python scripts/project_tools.py` 能成功执行
- [ ] 生成后的 `index.html` 可正常打开
- [ ] 首页中新增/修改的链接存在
- [ ] 作品索引与筛选没有明显错误
### 如果你改了部署工作流
请检查：
- [ ] 仍然会先执行项目级校验
- [ ] 仍然会注入统一返回首页按钮
- [ ] 重复执行不会无限重复注入标签
- [ ] 注入后仍然会再次检查本地链接
- [ ] 不会要求手册页手动改动
- [ ] 不会把首页生成与手册内部结构强耦合
---
## 9. 不推荐的做法
以下做法会增加未来维护成本，默认不建议：
- 手工直接改生成后的首页 HTML
- 为每个手册手动添加项目级返回按钮
- 要求新增手册必须接入统一头部 / 统一布局 / 统一组件
- 把首页逻辑写死在多个地方
- 为一个新手册新增过多必须字段，导致接入成本变高
项目的目标是：
> **新增手册时，最少只需要放文件夹并补一条登记信息。**
---
## 10. 推荐提交范围
### 合适的提交
- 更新首页文案
- 调整首页筛选与展示
- 新增手册注册表项
- 修复首页生成逻辑
- 优化部署工作流
- 更新项目说明文档
### 默认不应混在一起的提交
- 首页工程化优化
- 某个手册内部内容重写
- 某个手册的独立视觉大改
除非明确需要，否则项目级修改与手册内部修改应尽量分离。
---
## 11. 文档与脚本入口
项目级维护常用入口：
- `README.md`
- `ARCHITECTURE.md`
- `CONTRIBUTING.md`
- `_data/homepage-data.json`
- `_data/handbooks.json`
- `scripts/project_tools.py`
- `.github/workflows/deploy.yml`
- `agent-kit/README.md`（Agent 侧规则与检查脚本）
如果你不确定应该改哪里，优先从这几处开始，而不是直接改手册内部页面。
