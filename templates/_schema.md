# 风格模板结构（schema 3）

模板记录一条参考片的**风格指纹**：叙事、素材策略、运动语法、节奏、骨架、字幕、声音与品牌位。不保存原片素材、文案、角色与标识。

## 分类与版本

- 路径 `templates/<type-id>/<author-id>/v<N>.json`，模板 id 固定 `<type-id>/<author-id>`。
- `v<N>` 是同一参考片的提炼版本，不是不同风格；旧版保留、新版另存更高版本号，不覆盖。`show` / `apply` 可写 `id@v0` 指定版本，默认取最新。
- `schema` 固定为 `3`；旧 schema 1/2 模板待迁移。

## 字段

| 字段 | 写什么 |
|---|---|
| `narrative` | `structure` 结构、`hook` 开场钩子、`item_pattern` 单条结构、`ending` 收束、`presence` 出镜形态 |
| `material_strategy` | `types` 素材类型与优先级、`evidence_ratio` 参考片素材构成（真实实拍/截图/图表与图形/口播/生成的占比或角色，如「实拍与截图约 80%，口播 15%，图形 5%」）、`moving_ratio` 会动的素材占比、`static_to_motion` 静图如何动、`material_to_voice` 素材与口播关系、`crop_mode` 铺满/窗口/分屏 |
| `motion_grammar` | `camera` 镜头运动、`text_motion` 文字动效、`graphic_motion` 图形动效、`transitions` 转场、`sync` 触发点、`density` 动效密度、`signature_move` 记忆点 |
| `editing_rhythm` | `measured` 实测数字（切点、镜头时长、响度等）、`item_length` 单条时长、`voice_pace` 语速与停顿 |
| `composition` | `skeleton` 全屏/窗口/分屏/画中画、`hierarchy` 视觉层级、`zones` 区域角色（`role`/`content`/`relative_area`/`behavior`）、`fixed_vs_variable` 固定与可变 |
| `typography_captions` | `subtitle_style` 字幕形态、`subtitle_limits` 字幕可施工限制（`lines` 单/双行、`max_chars_per_line` 每行字数、`relative_height` 相对高度）、`title_style` 标题体系、`keyword_highlight` 关键词处理、`font_feel` 字体气质 |
| `visual_grammar` | `style_kind` 画法归类（手绘/矢量/贴纸/实拍混排）、`motif` 贯穿物或图形语言（无写「无」）、`forbidden` 画法禁忌数组（与版权向的 `do_not_copy` 分开） |
| `text_rules` | `max_chars_per_screen` 每屏字数上限、`number_check` 数字/专名核对要求、`note` 其他上屏文字限制 |
| `generation_policy` | `allowed` 允许的素材来源与生成类型数组、`limits` 生成素材的比例/帧数/时长上限（不生成写「不生成素材」） |
| `material_brief` | 素材采集标准：`sources` 来源优先级数组；`image`/`video`/`screenshot`/`text`/`article`/`website` 各写 `{standard, content, avoid}`——规格与数量、要什么、不要什么；不需要的写 `standard: "无"` |
| `color_atmosphere` | `roles` 色彩角色、`mood` 明暗气质、`texture` 背景纹理角色 |
| `sound_design` | `voice` 人声、`bgm` 风格与比例、`sfx_triggers` 音效类型与触发点、`silence` 停顿设计 |
| `brand_slots` | `defaults` 品牌默认位、`overrides` 本模板差异位；只写“位”，品牌名/logo/水印/口播图/贴纸/配色/字体一律用变量占位 |
| `engine_hint` | 推荐渲染引擎 id（`popost` / `garden-skills` / `fframes` / `remotion-sticker` 等），最新版必填；design 可按能力覆盖 |
| `scene_template` | 可复用场景骨架路径（如 `templates/<type>/<author>/scenes/` 下的 HTML/CSS/React/Rust 模板），可省略但 popost 风格建议提供 |
| `analysis` | `basis` 证据、`confidence_by_dim` 十项逐项置信度、`gaps` 证据缺口 |
| `replicate` | 正向复现要点，每条写“怎么动” |
| `variable` | 套模板时可替换项 |
| `do_not_copy` | 禁止照抄项，至少 3 条 |

## 写模板的规矩

- **先取证**：跑 `style.py analyze`，看 `opening_16s`、`cuts_representative`、`timeline_XX`、`cover` 与 **`segments/` 连续段（开头/结尾/切点/运动峰值的帧序列、sheet 与 clip）**；本机有 `popost` 时自动产出 `popost/`（`REFERENCE.md`、`timeline.md`、`shots/NN.md`、`shots/NN-frames.jpg`、`transitions/NN.jpg`、`measure.json`），逐镜头帧表与逐转场连续帧优先作为证据，`style.py extract` 会把切点/转场类型/相机/元素事件映射进 `transitions`、`beat_sheet`、`narrative_animation.text_beats`、`effects`；**动效必须看连续片段**，只看抽帧判不了的标“待核验”并进 `gaps`。
- **最新版必须有可执行动画字段**：`narrative_animation`、`effects` 不能省；签名素材（贴纸/信息图/短剧/截图）写进 `asset_manifest`，每条含 `id/kind/required/spec`，可选 `count/items/use`。`kivi-material` 按清单产出，`validate_storyboard` 检查清单必填项在分镜里落地。
- **真实素材优先（硬规则）**：`material_strategy.evidence_ratio` 必填。参考片以实拍/新闻/截图/图表/录屏等真实素材为主时，`asset_manifest` 必须包含 `collected_screenshot`、`collected_image`、`collected_video` 至少一项且 `required: true`；`material_brief.sources[0]` 必须是真实来源（原始出处/官网/官方社媒/同主题报道/公开数据），不得把生成服务排第一；`generation_policy.limits` 必须写明生成素材占比上限或「仅兜底」。`generated_*` 只能在 `generation_policy.allowed` 允许时作为兜底，不得替代 `collected_*` 必填项。
- **实测与推断分开**：数字抄 `analysis.json` 与 `shots.json`；推断标“推断：”。
- **动作契约（schema 3 可选增补，建议填）**：
  - `motion_metrics`：`median_motion`、`still_ratio_max`、`cuts_per_min`（抄 `shots.json` 的 `aggregate`/`cuts`）；
  - `media_policy`：`full_bleed`（是否全屏通栏）、`min_media_per_scene`、`static_to_motion`（静图必须叠加的素材运动原语）；
  - `shot_types[]`：`{name, skeleton, media_fill, overlay_layers, typical_duration_s, asset_kind}`；`asset_kind` 取 `generated_infographic/generated_sticker/generated_video/collected_screenshot/collected_image/brand_presenter`；
  - `beat_sheet[]`：`{trigger, layer, primitive, target, ease, duration_s}`，`primitive` 只能取 `packs/motion-kit.json` 的 id；
  - `asset_manifest[]`：签名素材清单 `{id, kind, required, count, spec, items?, use?}`，`kind` 与 `shot_types.asset_kind` 对齐。`collected_*` 必须来自 `assets/research/` 且 `spec` 写明来源链/署名；`generated_*` 仅 `generation_policy.allowed` 允许时使用，且不能顶替 `collected_*` 必填项。
  这些字段由 `style.py apply` 原样写入 `design/style-template.json`，再由 `kivi-design` 复制成 `storyboard.json` 的 `media[]`/`beats[]`（`media[].kind` 对齐 `asset_manifest.kind`）。
- **只写改变观感的元素**：构图写骨架、层级、区域角色与相对占比；不写精确像素坐标、具体 hex、圆点数量、字体文件名。
- **素材策略必填**：写清素材是会动的视频/动图/录屏，还是静图配叙事动画；静图如何动必须写。
- **采集标准必填**：`material_brief` 从 `material_strategy` 与 `generation_policy` 落成可执行的采集口径，供 `kivi-material` 按风格收素材；`sources` 按优先级排，`image.standard` 写清画幅、短边下限与每条数量（如「16:9 横屏优先，短边 ≥ 720px，每条 2-4 张」），不需要的类别 `standard` 写「无」。
- **能直接填 STYLE.md**：`visual_grammar`、`text_rules`、`generation_policy`、`subtitle_limits` 必填；不允许用「见参考片」「按引擎默认」这类空话留给 design 猜。
- **允许 design 决定**：人物站位与切换（由视频类型决定）、字幕字号与 logo 高度/水印透明度（从品牌包 theme 与引擎默认推导）、具体秒数（STYLE.md 不写秒）、分章画面与素材分配（由文案与素材清单决定）。
- **`replicate` 必须写运动**：每条包含“怎么动、什么时候动”，不能只写静态版式。
- **品牌位走默认**：logo 与水印默认左上角、片尾 2 秒品牌落版；模板只写差异位，不重复五处品牌注入。
- **声音没听不编**：没试听只写实测响度与静音，置信度降为 medium/low。
- **禁止照抄写具体**：栏目名、封面人物、原片截图、作者水印、片尾卡。
- **禁止硬编码绑定**：模板里不得出现具体品牌名、栏目名、logo/水印/口播图/贴纸文件名、具体配色 hex/字体名、具体文案/标题/话题。统一写变量占位：`{{brand.name}}`、`{{brand.channel}}`、`{{brand.logo}}`、`{{brand.logo_light}}`、`{{brand.logo_dark}}`、`{{brand.watermark}}`、`{{brand.presenter}}`、`{{brand.chibi}}`、`{{brand.tokens}}`、`{{brand.fonts}}`、`{{brand.voice}}`、`{{content.*}}`、`{{asset.*}}`。生成时由 `style.py apply` 的 `brand.variables` 与项目文案/素材注入；`style.py validate` 会拒绝硬编码品牌名/栏目名。
- 写完跑 `style.py validate` 与 `style.py index`。

## 骨架

```json
{
  "schema": 3,
  "id": "<type-id>/<author-id>",
  "type": { "id": "", "name": "" },
  "author": { "id": "", "name": "", "platform": "douyin", "followers": "" },
  "source": { "url": "", "title": "", "published": "", "duration_s": 0, "aspect": "9:16", "resolution": "720x1280", "chapters": 0 },
  "analysis": {
    "basis": [],
    "confidence_by_dim": {
      "narrative": "high", "material_strategy": "high", "motion_grammar": "medium", "editing_rhythm": "high",
      "composition": "high", "typography_captions": "high", "color_atmosphere": "high", "sound_design": "medium",
      "brand_slots": "high", "evidence": "high"
    },
    "gaps": []
  },
  "summary": "一句话说清风格与靠什么动",
  "description": "一段话：画幅、叙事、素材、运动、节奏、气质",
  "tags": [],
  "fit_scenarios": [],
  "narrative": { "structure": "", "hook": "", "item_pattern": "", "ending": "", "presence": "" },
  "material_strategy": { "types": [], "evidence_ratio": "", "moving_ratio": "", "static_to_motion": "", "material_to_voice": "", "crop_mode": "" },
  "motion_grammar": { "camera": "", "text_motion": "", "graphic_motion": "", "transitions": "", "sync": "", "density": "", "signature_move": "" },
  "editing_rhythm": { "measured": {}, "item_length": "", "voice_pace": "" },
  "composition": {
    "skeleton": "",
    "hierarchy": [],
    "zones": [{ "role": "", "content": "", "relative_area": "", "behavior": "" }],
    "fixed_vs_variable": ""
  },
  "typography_captions": {
    "subtitle_style": "",
    "subtitle_limits": { "lines": "", "max_chars_per_line": "", "relative_height": "" },
    "title_style": "", "keyword_highlight": "", "font_feel": ""
  },
  "visual_grammar": { "style_kind": "", "motif": "", "forbidden": [] },
  "text_rules": { "max_chars_per_screen": "", "number_check": "", "note": "" },
  "generation_policy": { "allowed": [], "limits": "" },
  "material_brief": {
    "sources": [],
    "image": { "standard": "", "content": "", "avoid": "" },
    "video": { "standard": "", "content": "", "avoid": "" },
    "screenshot": { "standard": "", "content": "", "avoid": "" },
    "text": { "standard": "", "content": "", "avoid": "" },
    "article": { "standard": "", "content": "", "avoid": "" },
    "website": { "standard": "", "content": "", "avoid": "" }
  },
  "color_atmosphere": { "roles": "", "mood": "", "texture": "" },
  "sound_design": { "voice": "", "bgm": "", "sfx_triggers": "", "silence": "" },
  "brand_slots": { "defaults": "左上角 logo + 水印；片尾 2 秒品牌落版", "overrides": [] },
  "replicate": [],
  "variable": [],
  "do_not_copy": []
}
```

## v3 扩展字段（封面 / 叙事动画 / 特效）

- `cover`：`required`、`description`、`visual`、`composition`、`motion`、`fallback`；封面主视觉必须是图片/截图/视频帧，禁止纯文字封面；0-1 秒至少 3 个动效节拍。
- `narrative_animation`：`role`、`layer_stack`、`timing`、`text_beats`（至少 2 个节拍，每个含 `name`/`motion`）、`effects`；文字/标签/标识/贴纸/特效都要有触发条件。
- `effects`：数组，每项含 `name`、`when`、`look`，可选 `duration`。
- **风格禁忌归模板**：某类风格不要什么（如持续扫描条、遮罩、大卡片盖素材）写进该模板的 `visual_grammar.forbidden`，由看片与设计阶段遵守；不要在通用校验脚本里硬编码风格禁词或用像素平坦块之类的代理指标代替看片。
- 模板必须给出 `narrative_animation`（或 `beat_sheet`），每场至少 2 个动画节拍；缺失时回 `style.py analyze/extract` 看参考片连续段补模板，不套通用动画兜底。
