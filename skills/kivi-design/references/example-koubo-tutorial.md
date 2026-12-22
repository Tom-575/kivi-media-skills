# STYLE.md · 格式样例（口播讲解片）

> **仅示范 STYLE.md 五节该写到什么粒度与格式，禁止照抄其中的风格、配色、字体、章节、贴纸或任何品牌/内容。**
> 本文件里的品牌、配色、字体、音色、章节、素材全部是变量占位：实际项目从 `design/style-template.json`、品牌包 `theme.json`/`brand.json`、`copy.txt`/`script.json` 注入。模板没有的字段回 `kivi-video-style-reuse` 补模板，不要从这里继承。

```markdown
# STYLE.md · {{content.title}}

## 1. 风格
- 风格标识：{{模板 <template-id>@<v> | 引擎风格包名 | 风格词}}
- 风格禁忌：{{模板 visual_grammar.forbidden；无则写「无」}}

## 2. 规格与品牌
- 品牌：{{brand.name}}（{{brand.id}}）· 主题 `{{style.pack}}`（配色与字体读 theme.json）
- 配色与字体：背景 `{{brand.tokens.bg}}`、主强调 `{{brand.tokens.accent}}`、次强调 `{{brand.tokens.accent2}}`、正文 `{{brand.tokens.ink}}`、卡片 `{{brand.tokens.white}}`；标题 `{{brand.fonts.title}}`，正文/字幕 `{{brand.fonts.body}}`
- 规格：{{content.aspect}} · {{runtime.width}}×{{runtime.height}} · {{runtime.fps}}fps
- 与品牌默认的差异：{{仅当音色/BGM/贴纸等与品牌包不同时写一行，否则删掉本行}}

## 3. 版式分区与常驻框架
- 分区：主素材区 {{全屏 | 窗口 | 分屏，占画幅比例}}；字幕带 {{底部高度占比，取自模板 subtitle_limits.relative_height}}；品牌位 {{左上/右上}}；安全区 底部 `{{brand.layout.safeBottom}}`，避开平台 UI
- 人物站位：{{无 | 全屏→右下小窗→全屏；站位与切换由视频类型决定}}
- 字幕：位置 {{底部居中}} · 字号 {{由引擎与 theme 推导}} · 每行 ≤{{模板 subtitle_limits.max_chars_per_line}} 字 · {{subtitle_limits.lines}} · {{底色/描边}} · 高亮 {{keyword_highlight}}
- 品牌位：
  - logo：{{开场与常驻}} · 左上 · 高 {{px，从 theme.layout 推导}} · 边距 {{px}}
  - 水印：{{brand.watermark}} · 位置与透明度读 `theme.json`
  - 片尾落版：`{{brand.logo}}` + `{{brand.channel}}` + `{{content.cta}}`
- 常驻元素：{{仅品牌位/字幕/章节标识/窗口框架；禁止扫描条、遮罩、持续漂浮；无则写「无」}}

## 4. 全局运动语法
- 画法：{{模板 visual_grammar.style_kind}}；贯穿物 {{visual_grammar.motif}}
- 上屏文字：每屏 ≤{{模板 text_rules.max_chars_per_screen}} 字 · 数字与专名 {{text_rules.number_check}} · {{text_rules.note}}
- 素材动态：{{模板 material_strategy.static_to_motion；静图默认推拉/摇移方向与幅度}}
- 素材生成：{{模板 generation_policy.allowed 与 limits}}
- 转场：{{模板 motion_grammar.transitions}}
- 文字与数字动效：{{模板 narrative_animation.text_beats / beat_sheet 归纳}} · 触发 {{口播句/词，不写秒}} · 起止 {{状态→状态}}
- 节奏：{{镜头随章节/口播句切换；每章约 n 场}}（实测 {{editing_rhythm.measured.median_shot_s}}s/镜，{{measured.cuts_per_min}} 切/分）
- 默认动画：{{按模板 narrative_animation/effects/beat_sheet 落地；每场至少 2 个节拍}}

## 5. 分章画面
- **{{章节 1 名}}**（{{chapter_id}}）｜起句「{{startKey}}」
  - 画面：{{开场画面}} → {{推进 1}} → {{推进 2}} → {{关键文字/数字/卡片}}
  - 动效：{{本章动效与触发词；与全局一致写「同全局」}}
  - 素材：{{本章用的 `{{asset.*}}` 截图/生成图/录屏/无}}
- **{{章节 2 名}}**（{{chapter_id}}）｜起句「{{startKey}}」
  - 画面：{{...}}
  - 动效：{{...}}
  - 素材：{{...}}
```

## 怎么用这份样例

1. 只看结构、粒度与写法：第 1–4 节必填、无写「无」；第 5 节每章三行（画面 / 动效 / 素材）。
2. 所有 `{{...}}` 来自当前项目上下文（`style.py apply` 写入的 `design/style-template.json` 与品牌包），不得替换成这份样例里曾经出现过的任何具体品牌、配色、章节或素材名。
3. 不写秒数：节奏写“随章节/口播句切换”，触发写口播句或词。
4. 动效必须写清「什么元素 + 触发词 + 起止状态」；禁止持续扫描条、持续遮罩、半屏阴影、整屏渐变、暗角。
