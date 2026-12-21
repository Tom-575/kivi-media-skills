---
name: kivi-design
description: 设计层：把风格模板、品牌包、文案与口播时间落成 design/STYLE.md 与 design/storyboard.json。做分镜、写 STYLE.md、定画面风格或版式时使用；提炼/选模板用 kivi-video-style-reuse。
---

# Kivi Design：分镜与风格设计

把风格、品牌、文案与口播时间落成 STYLE.md 与 storyboard.json，供确认与 pack 施工。

## 输入与产物

- 输入：`design/style-template.json` 或风格拆解（十项指纹、`visual_grammar`、`text_rules`、`generation_policy`、`brand_slots`、`replicate`、`do_not_copy`）；品牌 `theme.json`/`style.md`（tokens/fonts/layout/watermark/资产）；`meta.json`/`copy.txt`/`script.json`（画幅/fps/品牌/人物层/章节）；`out/words.json`（口播顺序）；`assets/research/` 已落盘图/视频/录屏。
- 产物：`design/STYLE.md`（`references/style-template.md` 五节）；`design/storyboard.json`（字段见 `../../references/design/guide.md`、`../../packs/scene-types.json`）。

## 流程

1. **读输入**；模板复用先 `style.py apply`。完成：风格/品牌/画幅/人物层/章节明确。
2. **写 STYLE.md** 五节。完成：无占位符。
3. **写 storyboard.json v3**：`chapters` 用口播原话 `startKey`；`scenes` 写 `id/chapter/type/atKey/content`；`media[]` 用真实落盘文件（选材按 `../kivi-material/SKILL.md` 优先级，`material_brief` 优先）；`beats[]` 每场 ≥2 个（≥1 个 media 运动 + ≥1 个 main/overlay 叙事动效），`primitive` 取 `../../packs/motion-kit.json`；`style/captions/audio` 对齐品牌包；先查 `engines/<id>/capabilities.json`。完成：`media[]`/`beats[]` 齐全。
4. **自检**：`validate_storyboard.py --workdir <wd> --engine <引擎>`、`validate_style.py --workdir <wd>`、`style.py verify --workdir <wd>`。完成：无 error。
5. **闸门**：3 张静帧 + 5 秒样段，确认后进 pack。

**完成标准**：校验通过、STYLE 五节齐全、每场真实 `media[]` + ≥2 `beats`、需封面时 `validate_cover.py` 通过、样段确认。

## 规则

- STYLE 第 1–4 节必填（无写「无」）；第 5 节每章写画面/动效/素材；全局写第 4 节，特例写第 5 节。
- 数值锚点：logo 高度/边距、水印、字幕、安全区、每章场数、静图动效方向与幅度、触发词与起止；字幕取 `subtitle_limits`，其余从 `theme.layout` 与引擎默认推导。
- 时间写口播锚点；节奏写“随章节/口播句切换”。
- STYLE 只写视觉规格与差异项；题材/人设、逐场景表、品牌规范、音色/BGM 留给对应文件。
- **动画兜底**：模板缺 `narrative_animation` 时用 `references/default-motion-kit.md`、`packs/default-motion-kit.json`；每场保持素材运动 + 叙事动效；原语取 `packs/motion-kit.json`（fframes 实现 `engines/fframes/template/src/motion.rs`）。
- 动画由口播/切换/叙事节点触发；常驻元素限于品牌位、字幕、进度条/章节标识与窗口/分栏框架；文字图形放安全区，素材主体保持可见。
- 封面需要时按 `../kivi-cover-reuse/SKILL.md` 写 `design/cover.json`，主视觉用真实图片/截图/视频帧。

## 导航

`references/style-template.md`、`references/example-koubo-tutorial.md`、`references/default-motion-kit.md`、`../../packs/default-motion-kit.json`、`../kivi-cover-reuse/SKILL.md`、`../../references/design/guide.md`、`../kivi-video-style-reuse/SKILL.md`、`validate_storyboard.py`、`validate_style.py`、`validate_cover.py`、`style.py verify`
