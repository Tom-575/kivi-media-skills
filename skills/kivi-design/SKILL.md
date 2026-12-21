---
name: kivi-design
description: 设计层分镜与风格导航——把风格设定、品牌包、文案与逐词时间变成 design/STYLE.md 与 design/storyboard.json，写清版式、字幕/品牌位、全局运动语法与分章画面。用户要做分镜、写 STYLE.md、定画面风格或版式、或 design 阶段缺规格时使用；只提炼或选风格模板用 kivi-video-style-reuse。
---

# Kivi Design：分镜与风格设计

design 阶段的执行 skill：把“这条片子长什么样、每一章画面怎么推进”落成两份产物，供用户确认、供 pack 阶段施工。

## 输入

| 来源 | 文件 | 取什么 |
|---|---|---|
| 风格 | `design/style-template.json`，或用户给的风格词/参考片拆解 | 模板标识、`narrative`/`material_strategy`/`motion_grammar`/`editing_rhythm`/`composition`/`typography_captions`（含 `subtitle_limits`）/`visual_grammar`/`text_rules`/`generation_policy`/`brand_slots`/`replicate`/`do_not_copy` |
| 品牌包 | `~/.kivi-media/brands/<系列>/theme.json`、`style.md` | 主题 `pack`、`tokens`、`fonts`、`layout`、`watermark`、资产清单 |
| 项目事实 | `meta.json`、`copy.txt`、`script.json` | 标题、画幅、fps、品牌、有无人物层、章节与口播 |
| 时间 | `out/words.json` 或 `avatar/words_final.json` | 口播句顺序，用来定分章与触发锚点（不写秒） |
| 素材 | `assets/research/` 等 | 可用的图、视频、录屏清单 |

## 产物

- `design/STYLE.md`：人读的视觉规格书，按 `references/style-template.md` 填。
- `design/storyboard.json`：机器可读分镜，字段见 `../../references/design/guide.md` 与 `../../packs/scene-types.json`。

## 流程

1. **读输入**：确认风格来源、品牌包、画幅、有无人物层、章节划分；模板复用时先 `style.py apply` 生成 `design/style-template.json`。
2. **写 STYLE.md**：按 `references/style-template.md` 五节填满（风格 / 规格与品牌 / 版式分区与常驻框架 / 全局运动语法 / 分章画面），写法参照 `references/example-koubo-tutorial.md`。
3. **写 storyboard.json（version 3）**：`chapters` 用口播原话 `startKey` 锚定；`scenes` 每场写 `id`、`chapter`、`type`、`atKey`、`content`，并强制写：
   - `media[]`：真实图片/视频/截图/视频帧（`type/path/role`，文件必须存在）；素材是底，文字图形只做叠加层；
   - `beats[]`：至少 2 个运动节拍，`{atKey,target,layer,primitive,params,ease,duration}`，primitive 只能取 `../../packs/motion-kit.json`；至少 1 个 media 层素材运动 + 1 个 main/overlay 叙事动效。先查引擎能力表 `engines/<id>/capabilities.json`，不支持的 primitive 换掉或换引擎。
   - `style` 引品牌 `pack` 与 tokens；`captions`、`audio` 对齐品牌包。
4. **自检**：`python scripts/design/validate_storyboard.py --workdir <wd> --engine <引擎>` 与 `python scripts/design/validate_style.py --workdir <wd>`；模板复用再跑 `python scripts/style/style.py verify --workdir <wd>`。
5. **闸门**：出 3 张风格静帧 + 5 秒样段，停下等用户确认，再进 pack。

**完成标准**：两份校验无 error；STYLE.md 五节齐全且数值锚点写到渲染可施工；每场有真实 `media[]` 与至少 2 个 `beats` 且无持续扫描条/遮罩/纯文字屏；如模板要求封面则 `validate_cover.py` 通过；静帧/样段获用户确认。

## 填写规则

- 第 1–4 节必填，没有的内容写「无」，不删节；第 5 节按章写，每章含画面、动效、素材三行。
- 数值锚点只写设计可控的量：logo 高度/边距、水印位置/尺寸/透明度、字幕位置/字号/每行字数、安全区比例、每章场数、静图动效方向与幅度、动效触发词与起止状态。字幕行数/每行字数/相对高度优先取 `subtitle_limits`，其余从品牌 `theme.layout` 与引擎默认推导。
- 不写秒数：片尾、转场、动效、每镜时长一律不写具体秒，节奏写成“随章节/口播句切换”，触发写成口播句或词。
- 全局默认写第 4 节，单章特例写第 5 节，不重复。
- 不写：题材/叙事视角/人设大段、逐场景完整表格、`brand_checklist` 全文、音色与 BGM 参数（除非与品牌默认不同）、贴纸清单与卡片圆角阴影等品牌规范。
- 允许用脚本批量生成 STYLE.md，但生成器必须套用完整模板，不得只填关键词过校验。
- **默认动画兜底**：风格模板没有 `narrative_animation` 或单章只写「硬切/缓推」时，套用 `references/default-motion-kit.md`、`packs/default-motion-kit.json` 与 `packs/motion-kit.json`；每个场景至少 2 个 beats（`media` 层素材运动 + `main/overlay` 层叙事动效），只有字幕变化不算动画；素材是底，禁止用内容块/大字卡盖住素材。
- **动效原语**：`beats[].primitive` 只能取 `packs/motion-kit.json` 的 id（kenburns/pan/punch-in/parallax/slam/pop/slide-in/rise/wipe-reveal/draw-path/count-up/highlight-box/stamp/shake/flash-cut/pulse/stagger-list/sticker-pop/type-on/marquee-ticker）；fframes 的 Rust 实现见 `engines/fframes/template/src/motion.rs`。
- **动画触发**：动画必须由口播句/词、素材切换或叙事节点触发；禁止无触发、全片常驻的装饰动画，尤其是持续扫描条/扫描线、持续遮罩、半屏阴影、整屏渐变、暗角、无意义循环漂浮。常驻元素只允许品牌位、字幕、进度条/章节标识和窗口/分栏框架（框架不动，内部素材要动）。
- **封面**：需要封面时按 `../kivi-cover-reuse/SKILL.md` 写 `design/cover.json`；主视觉必须是图片/截图/视频帧，禁止纯文字或纯色底封面。

## 导航

- STYLE.md 模板与填写规则 → `references/style-template.md`
- 示例（教程片按本模板重写） → `references/example-koubo-tutorial.md`
- 默认动画模板（缺动画时兜底） → `references/default-motion-kit.md`、`../../packs/default-motion-kit.json`
- 封面复刻 → `../kivi-cover-reuse/SKILL.md`
- 分镜字段与设计原则 → `../../references/design/guide.md`
- 风格模板提炼与选用 → `../kivi-video-style-reuse/SKILL.md`
- 校验脚本 → `../../scripts/design/validate_storyboard.py`、`../../scripts/design/validate_style.py`、`../../scripts/design/validate_cover.py`、`../../scripts/style/style.py verify`
