# 洛克王国世界图鉴数据仓库（Rocom Wiki Data）

本仓库归档《洛克王国世界》（Rocom）的 WIKI Lua 模块、独立赛季数据和整理后的图鉴表格，供玩家查阅及开发者二次使用。

> 数据仅作整理与归档，一切数值以[洛克王国世界 WIKI](https://wiki.biligame.com/nrc)实时页面为准。本项目不保证与游戏内最新版本完全同步。

[olddata/](./olddata/) 保存更新前 main 提交 `f98d670c978b3fe3971adbff6af0ec36de9ef81f` 的完整 `data/` 快照，供历史核对与恢复。日常查询和同步仍使用 `data/`。

## 目录结构

```text
.
├── data/
│   ├── wiki_modules/Pets/       # WIKI Module:Pets 的原始 Lua 数据镜像
│   ├── seasons/S4Season.lua     # 按赛季独立维护的 Lua 数据（S5Season.lua 同目录）
│   └── spreadsheets/            # 整理后的图鉴工作簿
├── tools/
│   ├── pet_data.py              # Lua 来源适配、解析和统一数据模型
│   ├── query_pet.py             # 本地查询命令
│   ├── build_site_data.py       # 生成网页使用的 JSON 数据
│   ├── sync_wiki.py             # 从 bwiki 比对/拉取 Lua 模块
│   └── s5_sync.py               # 解码 S5 压缩模块、维护赛季文件与 Excel
├── site/                        # GitHub Pages 静态查询表格
├── .github/workflows/pages.yml  # 自动构建和部署
├── LICENSE
└── README.md
```

归档数据集中在 `data/`，按来源和用途分类；`tools/` 放数据读取与构建工具。各 Lua 文件保留原始 table 结构，不会被工具改写。

## 查询方式

### 命令行

需要 Python 3，无第三方依赖。在仓库根目录执行：

```bash
python3 tools/query_pet.py 001
python3 tools/query_pet.py 星星眼
python3 tools/query_pet.py 463 --source seasons --season S4
python3 tools/query_pet.py 443 --all
```

### 同步 bwiki

```bash
python3 tools/sync_wiki.py            # 只比对
python3 tools/sync_wiki.py --apply && python3 tools/s5_sync.py --s4 --season --xlsx
python3 tools/s5_sync.py --xlsx --dry-run  # 预览 Excel 单元格差异
python3 -m unittest discover -s tools -p test_sync.py
python3 tools/build_site_data.py
```

完整同步需要 openpyxl。每次成功校验上游后都运行衍生同步，即使 Wiki 修订未变也可修复 Excel 的实际差异。API 响应不全、返回错误或现行模块缺页时会退出，停止这次衍生同步。明确缺页的历史归档继续保留。

默认查询全部来源。`--source catalog` 只查 WIKI EditableCatalog，`--source seasons` 查所有独立赛季文件；`--season S5` 可限制到单个赛季。查询适配器自动发现 `data/seasons/S数字Season.lua`，因此添加 `S5Season.lua`、`S6Season.lua` 后无需修改脚本中的赛季列表。多来源记录按 `pet_id` 路由到统一视图，现行 Wiki 的明确字段优先，独立赛季文件补足缺项。

数字参数按图鉴编号查询；名称支持部分匹配；`pet_` 参数按精灵 ID 查询。多个形态可用 `--all` 显示。

### GitHub Pages 表格

网页提供关键词搜索、赛季/来源/属性筛选、字段与比较方式可选的多条件 AND/OR 构造器、可选显示列、表头排序、分页、CSV 导出和可分享的查询链接。浏览器只读取静态 JSON，不需要后端服务或第三方运行时依赖。

在线查询：[https://jayegt002.github.io/rocom-wiki-data/](https://jayegt002.github.io/rocom-wiki-data/)。GitHub Pages 已启用 GitHub Actions 发布；推送到 `main` 会自动生成数据并部署，手工触发可在 Actions 页面运行 `Build and deploy data browser`。

本地预览：

```bash
python3 tools/build_site_data.py
python3 -m http.server 8000 --directory site
```

新增赛季 Lua 文件后，Pages 工作流会重新生成 JSON 并部署网站。仓库发布来源配置为 **GitHub Actions**，无需选择 `docs/` 或根目录作为发布文件夹；工作流将 `site/` 打包为 Pages 构建产物。

## 数据来源

### WIKI Lua 模块

`data/wiki_modules/Pets/` 镜像 WIKI 的 `Module:Pets/*` 数据；`data/wiki_modules/精灵图鉴/S5/` 镜像 S5 赛季压缩模块。主要文件如下：

| 文件 | 内容 |
|---|---|
| `data/wiki_modules/Pets/EditableCatalog.lua` | 精灵编号、名称、属性、种族值、蛋组、蛋重、性别比例、身高体重、星光值、洛克贝等图鉴资料 |
| `data/wiki_modules/Pets/data/Config.lua` | 血统列表及构建形态等全局配置 |
| `data/wiki_modules/Pets/data/Evolutions.lua` | 进化阶段与关系 |
| `data/wiki_modules/Pets/data/Handbooks.lua` | 栖息地、图鉴标题、话题、进度与奖励 |
| `data/wiki_modules/Pets/data/History.lua` | 技能及精灵数值调整历史 |
| `data/wiki_modules/Pets/data/Index.lua` | 精灵 ID 到图片文件名的映射 |
| `data/wiki_modules/Pets/data/Learnsets.lua` | 各血统和等级可习得的技能 |
| `data/wiki_modules/Pets/data/Overview.lua` | 搜索词与赛季信息 |
| `data/wiki_modules/Pets/data/SkillStoneTopics.lua` | 技能石话题、绑定精灵与图标 |
| `data/wiki_modules/Pets/data/Skills.lua` | 技能与特性资料 |
| `data/wiki_modules/Pets/data/Terms.lua` | 状态效果术语 |
| `data/wiki_modules/Pets/data/TrainingReference.lua` | 养成参考资料与图标映射 |
| `data/wiki_modules/Pets/data/Types.lua` | 系别克制关系与倍率 |
| `data/wiki_modules/Pets/EvolutionConditions.lua` | 特殊进化条件 |
| `data/wiki_modules/Pets/Theme.lua` | 系别主题色 |
| `data/wiki_modules/Pets.lua` | `Module:Pets` 主模块（数据装配与渲染逻辑） |
| `data/wiki_modules/Pets/SeasonConfig.lua` | 赛季视图配置：指向 `精灵图鉴/S5` |
| `data/wiki_modules/Pets/SeasonData.lua` | 公开图鉴适配器，引用 Editable 系列和 Codex 模块 |
| `data/wiki_modules/精灵图鉴/S5/配置.lua` | S5 赛季清单与 `dragon-tuples-1` 编码参数 |
| `data/wiki_modules/精灵图鉴/S5/数据/精灵.lua` | S5 精灵 Roster（压缩，解码后 32 条） |
| `data/wiki_modules/精灵图鉴/S5/数据/辅助.lua` | S5 的 Overview/Evolutions/Handbooks/Index/Types 补丁 |
| `data/wiki_modules/精灵图鉴/S5/数据/{技能,特性,关联}.lua` | S5 技能、特性与页面路由（压缩） |

### 独立赛季数据

`data/seasons/` 按赛季存放独立数据。`S4Season.lua` 保存 S4 月涌狂想赛季资料（图鉴 **443–468**，26 条）。`S5Season.lua` 按 `Pets/EditableOverview` 的 S5 标记收录 **41 个形态**，其中 9 个是编号 002–010 的「陪伴阿布的样子」。当前数据取自 `Pets/EditableCatalog`，本地旧压缩模块补充技能关联。已知星光值 32/41，另外 9 个活动形态的星光值和雌雄比例暂缺。480 鸡麻麻按 EditableCatalog 修订 24175 采用星光值 42。手册、进化和版本记录可确认活动形态身份，尚无可归到这 9 个稳定 ID 的星光值或雌雄比例。

Wiki 改版后，`Pets/data/Catalog`、`SeasonConfig` 和压缩包等历史文件仍保留。同步脚本遇到缺页不会删除本地文件。新增的 `EditableSettings`、`EditableIndex`、`EditableReferencePages` 和 `Codex/{Records,References}` 用于归档公开图鉴配置与引用逻辑。脚本仅解析 Lua 数据表，不执行模块。

S4 文件保持原有收录范围，以 EditableCatalog 为准。Wiki 缺失的字段保留既有记录，包括无上游星光值的 466 果实立方人。

### 图鉴工作簿

`data/spreadsheets/洛克王国世界图鉴Lite.xlsx` 汇总图鉴编号、家族、属性、蛋组、雌雄比例、身高体重、星光值、洛克贝、精灵蛋范围、赛季和分类等字段。隐藏工作表 `_wiki_pet_ids` 将行键关联到稳定 Wiki ID，25 列主表布局照旧。首次建立映射使用编号和完整形态名，并识别已核验的历史别名。以后 Wiki 改名仍按 ID 更新原行。057 梦游和 058 梦悠悠的旧名按幽系及 298–420 g 蛋重对应穿旧睡衣的形态，星星睡衣另有独立 ID。工作簿分类记录获取方式，与 Lua 的生物分类口径不同，沿用既有分类。赛季采用 EditableOverview 的明确 S1–S5 标记，Wiki 未标赛季的记录保留原值。仓库 review_gold 为星光值 ×50，Excel 基础洛克贝为 ×75。

## 版权与许可

- 数据资源来自[洛克王国世界 WIKI](https://wiki.biligame.com/nrc)，内容上传和维护者为 WIKI 贡献者。
- 当前 WIKI 站点声明：除另有标注外，原创文字及有权授权的资料整理成果采用 **CC BY-SA 4.0**。本仓库将对应的 WIKI 数据镜像和整理成果按 CC BY-SA 4.0 发布。
- 使用或分发时须注明 WIKI 来源、提供上游页面及许可链接、保留合理作者署名，并说明修改情况；演绎作品须采用 CC BY-SA 4.0 或兼容许可。该许可允许商业使用，但须继续遵守署名和相同方式共享条件。
- 游戏图片、立绘、音视频、标识等游戏及第三方素材不在本仓库 CC BY-SA 许可范围内，版权仍归各自权利人。
- 完整许可见 [LICENSE](./LICENSE) 和[CC BY-SA 4.0 法律文本](https://creativecommons.org/licenses/by-sa/4.0/legalcode.zh-Hans)。
## 更新时间

- WIKI 数据抓取开始时间：北京时间 2026-09-10 14:43:58（UTC+8）。
- 最近一次 WIKI 核验为北京时间 2026-12-21 16:08:06（UTC+8），EditableCatalog 修订 24175，共 674 个有编号形态。
- 最近一次赛季和工作簿同步为北京时间 2026-12-21 16:10:03（UTC+8），新增 9 个活动形态，Excel 共 600 条。494 呆呆铃、495 跳跳铃按 Wiki 补录星光值 32、56，496 铃兰夫人保留 80。
- 本次衍生数据修正为北京时间 2026-12-21 20:24:44（UTC+8），依据 EditableCatalog 修订 24175、EditableOverview 修订 23735。Excel 仍有 600 条记录，校正 98 行的 108 个单元格。480 鸡麻麻更新为星光值 42，493 阿布的身高与体重按 Wiki 校正。
- 更新规范：此后每次数据更新，均须在 README「更新时间」记录**完整详细时间**（北京时间，精确到秒并标注 UTC+8），不得以月/年级别的模糊时间代替。
- 最新资料请查阅 [洛克王国世界 WIKI 精灵图鉴](https://wiki.biligame.com/nrc/精灵图鉴)。
