---
name: kivi-video-style-reuse
description: 风格模板层导航——把参考片拆成可复用的风格指纹（叙事、素材策略、运动语法、节奏、骨架、字幕、画法禁忌、文字规则、生成政策）与素材采集标准（图片/视频/截图/文字/文章/网站），按类型与作者入库，做视频时选模板复现（带 LazyCat / Kivi 品牌位，不照抄原片）。用户要提炼或拆解参考片、建或选风格模板、做同款风格、问素材该按什么标准采集、检查模板能否支撑 STYLE.md 或复现是否带品牌元素时使用；只做分镜与风格设计用 kivi-design，只写稿用 kivi-script，只建品牌包用 kivi-brand。
---

# Kivi Video Style Reuse：风格模板库

把参考片拆成可复用的**风格指纹**，下次做视频直接套用。模板只借骨架与运动语法，素材、文案、角色、颜色值每条重做，品牌位强制注入 LazyCat / Kivi。

## 顶层原则（固定）

1. **信息优先**：一条片子先服务一个可复述的结论；运动、转场、字效为信息服务，不做无意义动效。
2. **画面持续有推进**：靠素材运动、镜头运动或叙事动画推进；静态卡片只作节奏点，整片不做静态 PPT 轮播。模板缺动画时用 `../kivi-design/references/default-motion-kit.md` 兜底；禁止持续扫描条、持续遮罩、半屏阴影和无意义常驻装饰动画。
3. **骨架随参考片，不随画幅**：横屏、竖屏都按参考片的骨架（全屏 / 固定窗口 / 分屏 / 人物框）复刻；画幅、人物层、引擎由项目与平台决定。
4. **复刻风格指纹，重做内容**：复刻叙事结构、素材策略、运动语法、节奏、构图、字幕与声音关系；素材、文案、角色、颜色值、标识重做。
5. **音画与安全区优先**：字幕与关键画面跟口播走；字幕带、平台 UI 与品牌位互相避让。品牌位以品牌包 `theme.layout` 为准，模板只写差异位。
6. **可施工**：模板字段必须能填满 STYLE.md 五节；写不出实测的标「推断」并进 `gaps`，不让下游猜。
7. **版权边界**：不复用原片素材、文案、角色、肖像、声音、片头片尾与作者水印；`do_not_copy` 至少 3 条。

版本是同一参考片的提炼迭代，不是风格：选风格看 `<type>/<author>`，默认最新版，版本只在回溯旧提取时指定。

## 字段

字段、写什么/不写什么、骨架与填写规矩以 `../../templates/_schema.md` 为准，缺必填项 `validate` 报错：

- **风格指纹十项**：`narrative`、`material_strategy`、`motion_grammar`、`editing_rhythm`、`composition`、`typography_captions`（含 `subtitle_limits`）、`color_atmosphere`、`sound_design`、`brand_slots`、`analysis`。
- **施工规则三组**：`visual_grammar`（`style_kind` / `motif` / `forbidden`）、`text_rules`（`max_chars_per_screen` / `number_check` / `note`）、`generation_policy`（`allowed` / `limits`）。
- **素材采集标准**：`material_brief`（`sources` 来源优先级；`image` / `video` / `screenshot` / `text` / `article` / `website` 各含 `standard` / `content` / `avoid`），由 `material_strategy` 与 `generation_policy` 落成，供 `kivi-material` 按风格收素材。
- **封面规范**：`cover`（是否必须有封面、构图、主视觉类型、0-1 秒动效、兜底），供 `kivi-cover-reuse` 复刻；封面主视觉必须是图片/截图/视频帧，禁止纯文字封面。

## 流程一：提炼新模板

1. **取证**：`python scripts/style/style.py analyze <视频链接或本地视频> --out <目录>`。
   - 先看 `opening_16s.jpg` 定钩子与第一眼，再看 `cuts_representative.jpg`、`timeline_XX.jpg` 与新增的 `shots/shots_table_XX.jpg`（每镜头代表帧 + 时长 + 运动量）。
   - **逐镜头实测**：读 `shots.json`（`shots[]`：`start/end/duration_s/motion_amount/static_ratio/luma_mean`；`aggregate`：`median_motion` 按镜头均值取中位、`median_frame_motion` 按帧取中位（`compare_render.py` 对照用）、`still_shots/max_shot_s`）。把指标、静止镜头、镜头时长分布抄进模板 `analysis.basis` 与 `motion_grammar.density`；`motion_amount` 是 0~1 的帧间灰度差，静止镜头（`static_ratio>=0.6`）需在 `gaps` 或 `motion_grammar` 说明原因。
   - 先看 `opening_16s.jpg` 定钩子与第一眼，再看 `cuts_representative.jpg` 与 `timeline_XX.jpg` 看结构与素材变化，配 `cover.jpg`。
   - 用 `source.mp4`、连续片段或 GIF 确认素材是视频还是静图、镜头怎么动、文字与图形怎么出现；只看抽帧判不了的写进 `gaps`。
   - 试听 `audio.m4a` 确认人声、BGM 与音效触发点；没试听只写实测响度与静音。
   - 切点、镜头时长、响度等实测值抄 `analysis.json`。
   - **完成标准**：十项元素各有实测或明确标「待核验」；`shots.json` 指标已写进模板。
2. **写模板**：按 `../../templates/_schema.md` 写 `../../templates/<type-id>/<author-id>/v<N>.json`；同作者同参考片重提炼另存更高版本，不覆盖旧版。
   - 十项元素、三组施工规则与 `material_brief` 逐项填；`replicate` 每条写清“怎么动”。
   - `material_brief` 写清图片/视频/截图/文字/文章/网站的规格数量、要什么、不要什么；`image.standard` 必须含画幅方向与短边下限（如「16:9 横屏优先，短边 ≥ 720px」），不需要的类别写 `standard: "无"`。
   - 写不出实测的字段标「推断：」并进 `gaps`。
   - 品牌位只写默认差异位；`do_not_copy` 至少 3 条。
   - **动作契约（可选增补字段，建议有）**：`motion_metrics`（抄 `shots.json` 的 `median_motion`/`still_ratio_max`/`cuts_per_min`）、`media_policy`（全屏铺底/每镜素材数/静图转运动方式）、`shot_types[]`（每类镜头的版式骨架、素材填充规则、叠加层位置）、`beat_sheet[]`（触发锚点→原语 `packs/motion-kit.json` id→缓动→时长区间）。这些字段会被 `kivi-design` 直接消费成 `media[]`/`beats[]`。
   - **完成标准**：模板能直接填满 `kivi-design` 的 STYLE.md 五节（见下方交接契约），`python scripts/style/style.py validate` 无 error。
3. **校验入库**：`python scripts/style/style.py validate && python scripts/style/style.py index`。
   - 把一句话概括、运动语法、素材策略、节奏与证据缺口交给用户确认。
   - **完成标准**：`validate` 通过、`index.json` 更新、用户确认摘要与缺口。

## 流程二：选模板做视频

1. **列模板**：`python scripts/style/style.py list`。同作者旧版本折叠为一条，默认取最新版；用户没指定时给 2 到 3 个候选，每个说清一句话风格与“靠什么动”。
2. **看细节**：`python scripts/style/style.py show <template-id>`，先读 `material_strategy`、`material_brief` 与 `motion_grammar`，再读构图、字幕、画法禁忌、文字规则、生成政策、品牌位与 `gaps`。
3. **套用到项目**：`python scripts/style/style.py apply <template-id> --workdir <wd> --brand <系列>`，写出 `design/style-template.json`（含模板全部字段与品牌 tokens / fonts / layout）；品牌包缺 logo 时停下来找用户要。素材采集早于 design 时，可直接把 `<template-id>` 传给 `material.py collect --style <template-id>` 按 `material_brief` 收；apply 之后 material 会自动读 `design/style-template.json`。
4. **交接设计**：交给 `../kivi-design/SKILL.md` 写 `design/STYLE.md` 与 `storyboard.json`；把 `brand_slots` 落到片头 logo、常驻水印、片尾落版。
   - **完成标准**：`design/style-template.json` 已生成，`brand_slots` 已写进 STYLE.md 品牌位。
5. **交付前检查**：`python scripts/design/validate_style.py --workdir <wd>` 与 `python scripts/style/style.py verify --workdir <wd>`；抽连续片段确认素材在动、动效演完、品牌位齐全、`do_not_copy` 未出现。

## 交接契约（给 kivi-design / kivi-material）

模板负责给源头，design 与 material 负责按项目落值：

| STYLE.md 小节 | 由模板提供（缺了算模板不合格） | 允许 design 决定（模板不写） |
|---|---|---|
| 风格 | `id`、`summary`、`visual_grammar.style_kind/motif/forbidden` | 风格词润色 |
| 规格与品牌 | `source.aspect`、品牌包 tokens/fonts/layout、`brand_slots` | 与品牌默认差异（音色/BGM） |
| 版式分区与常驻框架 | `composition.skeleton/zones/hierarchy`、`subtitle_style`、`subtitle_limits`、`brand_slots` | 人物站位与切换（按视频类型）、字幕字号、logo 高度与边距、水印透明度、安全区比例 |
| 全局运动语法 | `material_strategy`、`motion_grammar`、`editing_rhythm`、`text_rules`、`generation_policy` | 节奏改写成“随章节/口播句切换”（不写秒） |
| 分章画面 | `narrative.structure/item_pattern`、`replicate`、`variable` | 每章起句、画面推进、素材分配（读文案与素材清单） |
| 素材采集（给 kivi-material） | `material_brief`（`sources` 与六类 `standard`/`content`/`avoid`） | 具体某条新闻采哪张图/哪段视频、人工补截 |

- 模板里的实测秒数只作参考片证据，design 不照抄进 STYLE.md。
- 人物站位不进模板：出镜片与无人物片由视频类型决定。

## 复现边界

- 模板不绑定引擎，由 design 按内容、画幅与人物层选引擎。
- 借：叙事结构、素材策略、运动语法、节奏、骨架、字幕与声音关系、品牌位。
- 换：品牌标识、栏目名、口播人设、文案、素材、配色 token。
- 不复用：原片截图、主播肖像与声音、片头片尾、作者水印与账号名。

## 导航

- 模板字段与骨架 → `../../templates/_schema.md`
- 模板库索引 → `../../templates/index.json`
- 脚本 → `../../scripts/style/style.py`（`list` / `show` / `apply` / `verify` / `validate` / `index` / `analyze`）
- 分镜与风格设计 → `../kivi-design/SKILL.md`、`../../references/design/guide.md`
- 封面复刻 → `../kivi-cover-reuse/SKILL.md`
- 默认动画模板 → `../kivi-design/references/default-motion-kit.md`
