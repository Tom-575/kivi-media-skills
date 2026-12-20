---
name: kivi-style
description: 风格模板层导航——把参考视频链接或截图提炼成可复用的风格模板，按视频类型和作者入库，并在做视频时选模板复现（带 LazyCat / Kivi 品牌元素，不照抄原片）。用户要提炼视频风格、建或选风格模板、参考某条片子做同款风格、检查复现是否带品牌元素时使用；只写稿用 kivi-script，只建品牌包用 kivi-brand。
---

# Kivi Style：风格模板库

把一条参考片拆成可选择的模板，下次做视频直接选。模板只借风格结构，画面、文案、素材、角色每一条重做，并强制注入 LazyCat / Kivi 品牌元素。

## 分类规则

- 1 级分类是视频类型，2 级分类是作者，路径 `templates/<type-id>/<author-id>/template.json`。
- 模板 id 写 `<type-id>/<author-id>`，字段与写法见 `templates/_schema.md`。

## 流程一：提炼新模板

1. **抓素材**：`python scripts/style/style.py analyze <视频链接或本地视频> --out <目录>`。产出 `analysis.json`、`sheet.jpg` 总览和 `source.mp4`。链接抓不到时让用户给 3 到 5 张截图或本地视频。
2. **读画面**：看总览图和封面，按八项拆解风格：叙事、节奏、版式、配色、字体、动效、声音、素材。没看到的部分不编，把 `analysis.confidence` 降为 `medium` 或 `low`。
3. **写模板**：按 `templates/_schema.md` 写 `template.json`。`brand_injection` 五处填满，`do_not_copy` 至少写 3 条具体的禁止项。
4. **校验入库**：`python scripts/style/style.py validate && python scripts/style/style.py index`，把一句话概括和一段话说明交给用户确认。

**完成标准**：`validate` 通过、`index.json` 已更新、用户确认过模板摘要。

## 流程二：选模板做视频

1. **列模板**：`python scripts/style/style.py list`，按类型和作者展示；用户没指定时给 2 到 3 个候选和各自一句话。
2. **看细节**：`python scripts/style/style.py show <template-id>`。
3. **套用到项目**：`python scripts/style/style.py apply <template-id> --workdir <wd> --brand <系列>`，写出 `design/style-template.json`，同时读取品牌包的 logo、配色、字体并生成品牌套用清单。品牌包缺 logo 时停下来找用户要。
4. **进设计**：写 `design/STYLE.md` 和 `storyboard.json` 时读 `design/style-template.json`，把模板的 `replicate` 逐条落到分镜，把 `brand_injection` 落到具体场景。
5. **交付前检查**：`python scripts/style/style.py verify --workdir <wd>`。`STYLE.md` 要写清 logo、水印、片尾落版；成片抽帧确认片头 logo、右下角水印、片尾落版都在，`do_not_copy` 逐条没有出现。

**完成标准**：`design/style-template.json` 存在且 `verify` 通过；成片含片头 logo、常驻水印、片尾落版。

## 复现边界

- 模板不绑定引擎，选好模板后由 design 阶段按内容、画幅和人物层决定引擎。
- 借：叙事结构、节奏、版式关系、配色气质、动效语汇、素材类型。
- 换：品牌标识、栏目名、口播人设、文案、素材、配色 token 全部换成自己的。
- 不复用：原片截图、原片主播肖像与声音、原片片头片尾、作者水印与账号名。

## 导航

- 模板字段与骨架 → `templates/_schema.md`
- 模板库索引 → `templates/index.json`
- 脚本 → `scripts/style/style.py`（`list` / `show` / `apply` / `verify` / `validate` / `index` / `analyze`）
- 分镜与风格设计 → `references/design/guide.md`
