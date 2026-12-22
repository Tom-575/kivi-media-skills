# 阶段 4：分镜与风格设计

把口播稿变成一份引擎无关的分镜，并定下这条片子的视觉风格。

## 输入与产物

- 输入：`copy.txt`、`script.json`、品牌包 `theme.json` / `style.md`、音频与逐词时间（`avatar/words_final.json` 或 `out/words.json`）
- 产物：`design/STYLE.md`、`design/storyboard.json`、`design/cover.json`（如需封面）、`design/stills/`（风格静帧与 5 秒样段）
- 执行 skill：`../../skills/kivi-design/SKILL.md`；STYLE.md 模板与示例 → `../../skills/kivi-design/references/style-template.md`、`../../skills/kivi-design/references/example-koubo-tutorial.md`

## 设计前先想清楚

1. 观众看完能复述的一句话是什么？
2. 关键信息是什么（价格、数量、型号、结论）——做成压满画面的大字。
3. 有没有参考片？按五层拆：**动效语汇、节奏、版式、配色、元素**，问清哪几层照做、哪几层要换。
4. 每章一个视觉隐喻，画面随内容推进，不做成静态标题卡串烧。

## 用风格模板（可选）

参考片已经提炼成模板时，不重新拆片，直接选模板：

```bash
python scripts/style/style.py list
python scripts/style/style.py show <template-id>
python scripts/style/style.py apply <template-id> --workdir <wd> --brand <系列>
```

`apply` 写出 `design/style-template.json`，含模板全部字段（风格指纹、`visual_grammar`、`text_rules`、`generation_policy`、`subtitle_limits`、`replicate`、`variable`、`do_not_copy`）与品牌 tokens / fonts / layout。设计时按 `../../skills/kivi-video-style-reuse/SKILL.md` 的交接契约把字段落到 STYLE.md；完成分镜后跑 `python scripts/style/style.py verify --workdir <wd>`。模板只借风格结构，原片素材、文案、角色和标识一律不复用。

## storyboard.json

结构见 `../../references/pipeline.md` 与 `../../packs/scene-types.json`。要点：

- `chapters`：章节用口播原话 `startKey` 锚定，时间由逐词时间换算。
- `scenes`：每场有 `id`、`chapter`、`type`、`atKey`（念到哪句/哪个词出现）、`content`、`media`、`beats`；`native` / `motion` 可选。
- **version 3 强制契约**（新分镜一律写 `"version": 3`）：
  - `media[]`：每场至少 1 个真实素材 `{ "type": "image|video|screenshot|frame|gif", "path": "assets/...", "role": "background|evidence|broll|insert|sticker|infographic|annotation", "kind": "asset_manifest 的 kind", "id": "叠加层 id", "rect": [x,y,w,h], "motion": { "primitive": "kenburns", "params": {} } }`，文件必须存在；presenter 场可用数字人视频代替。禁纯色/纯文字画面。模板有 `asset_manifest` 时，必填 `kind` 必须出现，贴纸必须有 `role=sticker` 层与对应弹出节拍。
  - `beats[]`：每场至少 2 个运动节拍 `{ "atKey": "口播词", "target": "图层/元素", "layer": "media|main|follow|ground|overlay", "primitive": "packs/motion-kit.json 的 id", "params": {}, "ease": "out|out-back|spring|...", "duration": 0.4 }`。至少 1 个 `layer=media`（静图 kenburns/pan/punch-in）和 1 个 `layer=main|overlay|follow`（标题/数字/标签/标记）。
  - 素材是底、文字图形是叠加层，禁止大底板盖住素材；禁止持续扫描条/遮罩/整屏渐变等常驻动画。
  - 引擎能力：`validate_storyboard` 会读 `engines/<id>/capabilities.json`，不支持的 primitive（如 fframes 的 `sticker-pop`）报错并给 fallback。
- `type` 用核心词表（title / triCards / bigNumber / comparison / checklist / mockTyping / stickerBubble / timeline / diagram / whiteboardDraw / bulletList / image / quote / cta / custom），引擎可扩展 `native`。
- `style`：引用品牌包 `pack` 与 tokens；`layout` 写人物站位变化（如 full → pip → full）。
- `captions`：字幕源与关键词高亮；`audio`：人声、BGM、音效。

## 校验与闸门

```bash
python scripts/pipeline.py design --workdir <wd>
```

- 校验：JSON 结构、章节引用、场景类型、`atKey` 是否能在 `copy.txt` 中找到、引擎是否支持该类型；version 3 还校验 `media[]` 文件存在、`beats[]` 数量与 primitive 合法性、引擎能力表；STYLE.md 五节齐全、无占位符、分章画面含画面/动效/素材三行（`../../scripts/design/validate_style.py`）。
- **风格样张关口**：先出 3 张代表性静帧 + 5 秒样段（或引擎要求的分镜确认），停下等用户点头，再全量渲染。

## 两种模式

- **design-first**（`remotion-sticker`）：分镜可粗可细，视觉概念每条重新设计，组件库只做执行加速。
- **engine-native**（`whiteboard-teacher` / `garden-skills` 的 `motion-showreel` / `fframes`）：沿用引擎自己的分镜方法写细，适配器把 storyboard 翻成引擎工程；设计闸门和五层拆解仍然保留。

## 完成标准

`storyboard.json` 通过 `validate_storyboard` 无 error，`STYLE.md` 按 `../../skills/kivi-design/references/style-template.md` 五节填满且 `validate_style.py` 无 error，静帧/样段已获用户确认。
