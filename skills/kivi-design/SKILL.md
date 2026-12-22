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

1. **读输入并选引擎**；模板复用先 `style.py apply`。完成：风格/品牌/画幅/人物层/章节明确，引擎已定。
   - **引擎路由（先于写分镜）**：参考片/模板是贴纸信息图、便签排版、方格纸科普、多图层文字动画、强排版标题等 HTML/CSS 友好风格 → 选 `popost`（读 `../../repos/popost/skills/popost/SKILL.md`、`../../references/engines/popost.md`，产出 `project/video.json` + `project/scenes/*.html`）；只有简单 SVG 布局或需要 Rust 逐帧控制时才用 `fframes`。不要默认 fframes。
   - **fframes + garden 组合**：`fframes` 负责渲染，`garden-skills` 负责素材与音频工具（`figure-studio` 图解、`sound-studio` 混音/音效、`motion-showreel` 代码动效）；缺素材时先调本地生图模型（`scripts/image/gen.py` / `gen_assets.py --use-model`），模型不可用再程序化兜底。模板风格必须来自参考片/用户指定模板，禁止把 `templates/weekly-ai-roundup`（AI 资讯快讯）套到其他风格上。
2. **写 STYLE.md** 五节。完成：无占位符。
3. **写 storyboard.json v3**：`chapters` 用口播原话 `startKey`；`scenes` 写 `id/chapter/type/atKey/content`；`media[]` 用真实落盘文件（选材按 `../kivi-material/SKILL.md` 优先级，`material_brief` 优先）；`beats[]` 每场 ≥2 个（≥1 个 media 运动 + ≥1 个 main/overlay 叙事动效），`primitive` 取 `../../packs/motion-kit.json`；`style/captions/audio` 对齐品牌包；先查 `engines/<id>/capabilities.json`。完成：`media[]`/`beats[]` 齐全。
   - 选 `popost` 时，同一步产出 `project/video.json` + `project/scenes/*.html`：每场 HTML 用真实 CSS 排版（便签、标签、大数字、透明贴纸 `<img>`、荧光笔/红笔 SVG、真实字体/阴影/旋转），逐元素 keyframes 做入场/回弹/扫过/绘制；**禁止**把整张信息图/文字烘焙成 PNG 当画面，**禁止**只做“底图 + 大字”。
   - 画面质量下限：每场至少 1 个主视觉素材 + 2 个独立图层/贴纸 + 明确文字层级（标题/标签/正文分开）+ 逐元素延迟；参考片里的便签、贴纸、荧光笔、红笔、大数字要逐类落到 HTML/CSS 元素。
4. **自检**：`validate_storyboard.py --workdir <wd> --engine <引擎>`、`validate_style.py --workdir <wd>`、`style.py verify --workdir <wd>`。完成：无 error。
   - garden-skills 不需要手写 HTML：`pack` 前会用 `scripts/design/compile_garden.py` 把 `storyboard.json` 编译成 `package/garden/`（`window.render(t)` 工程）并自动注入变量；要自定义画面时才手写 `package/garden/`（存在则跳过编译）。
5. **闸门**：3 张静帧 + 5 秒样段，确认后进 pack。

**完成标准**：校验通过、STYLE 五节齐全、每场真实 `media[]` + ≥2 `beats`、需封面时 `validate_cover.py` 通过、样段确认。

## 规则

- STYLE 第 1–4 节必填（无写「无」）；第 5 节每章写画面/动效/素材；全局写第 4 节，特例写第 5 节。
- 数值锚点：logo 高度/边距、水印、字幕、安全区、每章场数、静图动效方向与幅度、触发词与起止；字幕取 `subtitle_limits`，其余从 `theme.layout` 与引擎默认推导。
- 时间写口播锚点；节奏写“随章节/口播句切换”。
- STYLE 只写视觉规格与差异项；题材/人设、逐场景表、品牌规范、音色/BGM 留给对应文件。
- **模板动画优先**：必须按模板的 `narrative_animation`/`effects`/`beat_sheet` 与 `shot_types` 落 `beats[]`，不得退化成通用「截图 kenburns + 标题 slam」；模板缺这些字段就回 `kivi-video-style-reuse` 补模板，不套通用动画凑数。每场保持素材运动 + 叙事动效；原语取 `packs/motion-kit.json`（fframes 实现 `engines/fframes/template/src/motion.rs`）。
- **签名素材必须落地**：模板有 `asset_manifest` 时，先跑 `scripts/material/gen_assets.py`，分镜 `media[].kind` 对齐清单；贴纸用 `role: "sticker"` + `rect` + `id` 作为叠加层，`beats[]` 用 `sticker-pop`/`pop` 指向该 id；信息图/短剧用 `role: "infographic"`/`background` + 对应 `kind`。`generated_infographic` 的 PNG 只是底图/便签件，文字与排版在 popost HTML/CSS 里合成，不直接整张上屏。
- **画中画/小窗常驻必须全程真人动态**：模板 `media_policy.pip.required=true` 时，中段每个场景都要有覆盖场景时长的 `brand_presenter` 视频（按口播句逐段生成，时长与配音句一致），禁止用静态口播图或循环短片段兜底；`pipeline.py design` 会跑 `scripts/design/presenter_coverage.py` 门禁。
- **不盖素材**：禁止大面积纯色/半透明卡片底板遮挡素材；标题/标签/便签用描边、阴影、小标签或小面积便签承载。
- **禁止硬编码，全部变量化**：模板、storyboard、STYLE.md、popost scenes HTML、fframes lib.rs 都不得写死品牌名、栏目名、logo/水印文件、口播图/贴纸文件、配色/字体、具体文案/标题/话题。统一用变量占位并在生成时注入：`{{brand.name}}`、`{{brand.channel}}`、`{{brand.logo}}`、`{{brand.logo_light}}`、`{{brand.logo_dark}}`、`{{brand.watermark}}`、`{{brand.presenter}}`、`{{brand.chibi}}`、`{{brand.tokens}}`、`{{brand.fonts}}`、`{{brand.voice}}`、`{{content.*}}`、`{{asset.*}}`。品牌变量来自 `design/style-template.json` 的 `brand.variables` 与品牌包文件；内容/素材变量来自 `copy.txt`、`script.json`、`assets/`。交付前 grep 确认场景文件里没有品牌字面量。
- 动画由口播/切换/叙事节点触发；常驻元素限于品牌位、字幕、进度条/章节标识与窗口/分栏框架；文字图形放安全区，素材主体保持可见。
- 封面需要时按 `../kivi-cover-reuse/SKILL.md` 写 `design/cover.json`，主视觉用真实图片/截图/视频帧。

## 导航

`references/style-template.md`、`references/example-koubo-tutorial.md`（仅示范格式与粒度，全部变量占位，禁止照抄内容）、`../../packs/motion-kit.json`、`../kivi-cover-reuse/SKILL.md`、`../../references/design/guide.md`、`../kivi-video-style-reuse/SKILL.md`、`validate_storyboard.py`、`validate_style.py`、`validate_cover.py`、`style.py verify`
