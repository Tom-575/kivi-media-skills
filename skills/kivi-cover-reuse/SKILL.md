---
name: kivi-cover-reuse
description: 封面复刻层导航——把参考片的封面/首帧拆成可复用封面规格（构图、主视觉、标题层级、标签/贴纸、品牌位、0-1 秒动效），再用真实图片/截图/视频首帧复刻新封面。用户要复刻参考片封面、补模板 cover 字段、做视频封面或检查封面是否用了图片/视频时使用；只做分镜与风格设计用 kivi-design，只收素材用 kivi-material。
---

# Kivi Cover Reuse：封面复刻

封面是独立交付物，不是「标题场景」的附属。先拆参考封面，再按新主题换素材、换文案、换品牌，禁止照抄原片人物/标识/文案。

## 输入

| 来源 | 取什么 |
|---|---|
| 参考封面/首帧 | `cover.jpg`、`opening_16s.jpg` 或视频 0-1 秒连续帧 |
| 风格模板 | `cover`、`composition`、`typography_captions`、`color_atmosphere`、`brand_slots`、`do_not_copy` |
| 品牌包 | `theme.json`、logo、水印、贴纸、配色、字体 |
| 主题素材 | `assets/research/` 里的主视觉图、官网截图、视频帧；`copy.txt` / 标题 |

## 流程

1. **取证**：看参考封面与 0-1 秒连续帧，记下：
   - 画幅与构图（窗口/人物/主视觉占画面比例、上下留白）；
   - 主视觉是什么（人物照/产品图/网页截图/视频首帧）；
   - 标题层级、字号关系、颜色、描边/底板；
   - 标签、贴纸、箭头、logo、水印的位置；
   - 0-1 秒动效（推近、滑入、弹入、下划线、贴纸探头、切换）。
2. **写 `design/cover.json`**：按下面字段落盘；缺项用 `kivi-material` 补素材，不靠纯文字封面。
3. **选主视觉**：必须真实图片/截图/视频首帧；优先与标题语义一致、主体清晰、短边 ≥ 720px 的图。没有就换来源、截网页、抽视频帧，最后才用品牌字卡叠在截图上。
4. **复刻**：把 `cover.json` 交给渲染器/设计脚本生成封面；品牌位按 `brand_slots` 注入；标题、标签、贴纸用描边/阴影/小标签，不用大面积卡块。
5. **校验**：`python scripts/design/validate_cover.py --workdir <wd>`；抽帧检查标题不压主体、不重叠图片自带文字、贴纸不挡字幕/logo。

## `design/cover.json` 字段

```json
{
  "required": true,
  "aspect": "16:9 | 9:16",
  "reference": "参考封面路径或来源说明",
  "visual_source": {
    "type": "image | screenshot | video_frame",
    "path": "assets/research/.../images/xxx.png",
    "fallback": "无主视觉时的截图/视频帧兜底"
  },
  "composition": {
    "zones": ["主视觉区", "标题区", "标签区", "品牌位"],
    "whitespace": "上下留白比例/窗口尺寸",
    "readability": "文字描边/阴影/小标签；禁止大面积卡块"
  },
  "title": {"main": "主标题", "sub": "副标题/栏目名", "highlight": ["关键词"]},
  "tags": ["划重点", "数据", "NEW"],
  "stickers": ["品牌贴纸名称"],
  "brand_slots": {"logo": "左上角", "watermark": "右下角", "end_card": "无"},
  "motion": [
    {"element": "主视觉", "action": "1.08→1.0 回弹推近", "trigger": "0-1s"},
    {"element": "主标题", "action": "1.25→1.0 砸入/滑入", "trigger": "开场"},
    {"element": "下划线", "action": "从左到右绘制一次", "trigger": "标题落定"},
    {"element": "贴纸", "action": "探头/弹出", "trigger": "情绪词"}
  ],
  "forbidden": ["纯文字封面", "纯色底封面", "持续扫描条", "半屏遮罩", "照抄原片人物/标识/文案"]
}
```

## 硬规则

- 封面必须有图片、截图或视频首帧作主视觉，禁止纯文字或纯色底封面。
- 主视觉至少占内容区 60%；标题不得与图片自带文字重叠；贴纸不挡字幕/logo/主体。
- 至少 3 个 0-1 秒动效节拍；禁止持续扫描条、持续遮罩、静态封面。
- 不复用原片封面人物、原片标题文案、作者水印与标识；参考片只借构图与动效语汇。

## 导航

- 校验脚本 → `../../scripts/design/validate_cover.py`
- 默认动画模板 → `../kivi-design/references/default-motion-kit.md`
- 风格模板 → `../kivi-video-style-reuse/SKILL.md`
- 素材采集 → `../kivi-material/SKILL.md`
