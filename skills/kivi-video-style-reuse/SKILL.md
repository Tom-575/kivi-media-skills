---
name: kivi-video-style-reuse
description: 风格模板层：把参考片拆成风格指纹与素材标准，按类型/作者入库；做视频时选模板复现并注入品牌位。提炼/拆解参考片、建或选模板、做同款风格、定素材标准时使用；分镜用 kivi-design，写稿用 kivi-script，品牌包用 kivi-brand。
---

# Kivi Video Style Reuse：风格模板库

把参考片拆成可复用的**风格指纹**，做视频时直接套用。模板只保存结构、版式与运动语法；品牌资产、文案、素材、角色、配色、字体、音色全部是变量，生成时从品牌包与项目文件注入。

## 原则

- **信息优先**：一条片子服务一个可复述结论；运动/转场/字效为信息服务。
- **画面持续推进**：每镜保持素材运动、镜头运动或叙事动画；静态卡片作节奏点；模板必须写出 `narrative_animation`/`effects`/`beat_sheet`，缺了回看参考片连续段补模板，不套通用动画兜底。
- **风格来源隔离**：模板库里 `templates/weekly-ai-roundup/*` 只适用于 AI 资讯快讯；复刻其他参考片必须从参考片的连续段/抽帧重建视觉语法（版式、便签/贴纸/高亮、配色、字体、engine_hint），不得套用现有 AI 资讯模板的 cream 卡片/标题 slam/大数字骨架。
- **骨架随参考片**：横竖屏按参考片骨架（全屏/固定窗口/分屏/人物框）；画幅、人物层、引擎由项目决定。
- **复刻指纹，重做内容**：复刻叙事、素材策略、运动语法、节奏、构图、字幕与声音关系；素材、文案、角色、颜色、标识重做。
- **真实素材优先**：参考片以实拍/新闻画面、截图/文档、图表、录屏为主时，模板必须把 `collected_screenshot` / `collected_image`（有视频加 `collected_video`）写进 `asset_manifest` 必填项，`material_brief.sources` 真实来源排在生成服务前，`generation_policy.limits` 写明生成素材占比上限；生成素材只作无公开素材时的兜底。不复用原片画面 ≠ 不用真实素材。
- **音画与安全区**：字幕与关键画面跟口播走；字幕带、平台 UI、品牌位互相避让；品牌位以 `theme.layout` 为准，模板写差异位。
- **可施工**：字段能填满 STYLE.md 五节；未实测标「推断」并进 `gaps`。
- **版权边界**：不复用原片素材、文案、角色、肖像、声音、片头片尾与作者水印；`do_not_copy` ≥3 条。

版本是同一参考片的提炼迭代：选风格看 `<type>/<author>`，默认最新版。

## 字段

以 `../../templates/_schema.md` 为准，缺必填项 `validate` 报错：

- **十项指纹**：`narrative`、`material_strategy`、`motion_grammar`、`editing_rhythm`、`composition`、`typography_captions`（含 `subtitle_limits`）、`color_atmosphere`、`sound_design`、`brand_slots`、`analysis`。
- **施工规则**：`visual_grammar`、`text_rules`、`generation_policy`。
- **素材标准**：`material_brief`（`sources` 优先级；六类 `standard/content/avoid`）。
- **封面**：`cover`（必需性、构图、主视觉类型、0-1 秒动效、兜底），主视觉用图片/截图/视频帧。

## 流程一：提炼新模板

1. **取证**：`python scripts/style/style.py analyze <视频链接或本地视频> --out <目录>`（本机有 `popost` 时自动跑 `popost video describe --no-speech --no-sound-analysis` 本地拆解，0 credits，证据落 `<目录>/popost/`：`REFERENCE.md`、`timeline.md`、`shots/NN.md`、`shots/NN-frames.jpg`、`transitions/NN.jpg`、`measure.json`；`--no-popost` 可关闭；`extract` 会把切点/转场类型/相机/元素事件自动映射进 `transitions`、`beat_sheet`、`narrative_animation.text_beats`、`effects`、`analysis.gaps`）。看 `opening_16s.jpg`、`cuts_representative.jpg`、`timeline_XX.jpg`、`shots/shots_table_XX.jpg`、`cover.jpg`，并逐段看 `segments/`（开头/结尾/切点前后/运动峰值的 6fps 连续帧序列、`sheet.jpg`、`clip.mp4`）；读 `shots.json` 的 `shots[]` 与 `aggregate`，把指标、静止镜头、时长分布写进 `analysis.basis` 与 `motion_grammar.density`；动效必须基于连续段核验并写进 `narrative_animation`/`effects`/`asset_manifest`，抽帧判不了的进 `gaps`；试听 `audio.m4a`，未试听只写实测响度与静音。完成：十项各有实测或标「待核验」，`shots.json` 指标进模板，签名动画有连续段证据，**`material_strategy.evidence_ratio` 写明参考片真实素材与生成/图形/口播的占比或角色**。**同时记录 `engine_hint`**：贴纸信息图/便签排版/方格纸科普/多图层文字动画/强排版标题 → `popost`（版式与文字在 HTML/CSS 合成）；简单 SVG 布局或长片/数据密集动画 → `fframes`；白板逐笔讲解 → `whiteboard-teacher` / `whiteboard-teacher-motion`；有数字人贴纸 MG → `remotion-sticker`；无明确偏好 → `garden-skills`。并记录版式语法（便签/标签/大数字/贴纸位置/荧光笔/红笔/字重字号），不要只写「贴纸弹出」四个字。
2. **写模板**：按 `../../templates/_schema.md` 写 `../../templates/<type-id>/<author-id>/v<N>.json`；同参考片重提炼递增版本，保留旧版。填十项、三组施工规则、`material_brief`；`replicate` 每条写清怎么动；未实测标「推断：」并进 `gaps`；品牌位只写差异位；`do_not_copy` ≥3 条；`material_brief` 写清六类规格数量与取舍，`image.standard` 含画幅方向与短边下限，不需要的写 `standard: "无"`；建议加 `motion_metrics`、`media_policy`、`shot_types[]`、`beat_sheet[]`。**真实素材硬规则**：`evidence_ratio` 显示真实素材为主时，`asset_manifest` 必须含 `collected_screenshot`/`collected_image`/`collected_video` 至少一项且 `required: true`，`material_brief.sources[0]` 不得是生成服务，`generation_policy.limits` 写明生成占比上限（如「生成素材 ≤ 30%，仅作兜底」）；`style.py validate` 会拦截。完成：能填满 STYLE.md 五节，`style.py validate` 无 error。
3. **校验入库**：`python scripts/style/style.py validate && python scripts/style/replay_check.py <type>/<author> && python scripts/style/style.py index`；`replay_check` 验证严格 schema、engine_hint 可用、原语能力、场景骨架无硬编码并用夹具品牌 apply 一次。把一句话概括、运动语法、素材策略、节奏与缺口交用户确认。完成：`validate`/`replay_check` 通过、`index.json` 更新、用户确认。

## 流程二：选模板做视频

1. `style.py list` 列模板（旧版折叠、默认最新，未指定给 2–3 个候选）；`style.py show <id>` 先读 `material_strategy`/`material_brief`/`motion_grammar`，再读构图、字幕、规则、品牌位与 `gaps`。
2. `style.py apply <id> --workdir <wd> --brand <系列>` 写出 `design/style-template.json`；品牌缺 logo 时找用户要；素材早于 design 时把 `<id>` 传给 `material.py collect --style`。
3. 交给 `../kivi-design/SKILL.md` 写 STYLE.md 与 storyboard.json，把 `brand_slots` 落到片头 logo、常驻水印、片尾落版。
4. 交付前：`validate_style.py --workdir <wd>`、`style.py verify --workdir <wd>`；抽连续片段确认素材在动、动效演完、品牌位齐全、`do_not_copy` 未出现。

## 交接与边界

- 模板给源头：`id/summary`、`visual_grammar`、`source.aspect`、`composition.skeleton/zones/hierarchy`、`subtitle_style/limits`、`material_strategy`、`motion_grammar`、`editing_rhythm`、`text_rules`、`generation_policy`、`narrative.structure/item_pattern`、`replicate`、`variable`、`brand_slots`、`material_brief`。
- design 落项目值：风格词润色、音色/BGM 差异、人物站位、字幕字号、logo 高度边距、水印透明度、安全区、口播锚点节奏、每章起句/推进/素材分配、具体选图/选视频与人工补截；实测秒数只作参考证据，人物站位不进模板。
- 模板写 `engine_hint` 推荐引擎（popost / garden-skills / fframes / remotion-sticker / whiteboard-teacher），design 可按实际能力覆盖；借叙事/素材策略/运动语法/节奏/骨架/字幕与声音关系/品牌位，换品牌标识/栏目名/口播人设/文案/素材/配色 token，不复用原片截图/主播肖像与声音/片头片尾/作者水印与账号名。
- **真实素材边界**：参考片原画面、台标、原片人物肖像不可复用；同主题的公开报道截图、官方页面、官方社媒、公开数据图表可以采集并标注来源后使用，不能因为版权边界把整片降级成生成插画。
- **模板与场景禁止硬编码**：不得写死品牌名、栏目名、logo/水印/口播图/贴纸文件、具体配色/字体、具体文案/标题/话题；统一写变量占位 `{{brand.name}}`、`{{brand.channel}}`、`{{brand.logo}}`、`{{brand.logo_light}}`、`{{brand.logo_dark}}`、`{{brand.watermark}}`、`{{brand.presenter}}`、`{{brand.chibi}}`、`{{brand.tokens}}`、`{{brand.fonts}}`、`{{brand.voice}}`、`{{content.*}}`、`{{asset.*}}`，生成时由 `style.py apply` 的 `brand` 块与项目文案/素材注入。`style.py validate` 会拦截模板中的硬编码品牌名/栏目名。

## 导航

`../../templates/_schema.md`、`../../templates/index.json`、`../../scripts/style/style.py`（`list/show/apply/verify/validate/index/analyze`）、`../kivi-design/SKILL.md`、`../../references/design/guide.md`、`../kivi-cover-reuse/SKILL.md`、`../../packs/motion-kit.json`
