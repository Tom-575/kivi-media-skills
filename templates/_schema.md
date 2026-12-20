# 风格模板结构

一个模板描述一条参考片的风格结构，供下次复现时选用。模板只记录风格与约束，不保存原片素材、原片文案或原片角色。

## 分类与路径

- 1 级分类是视频类型：`templates/<type-id>/`
- 2 级分类是视频作者：`templates/<type-id>/<author-id>/template.json`
- 模板 id 固定写成 `<type-id>/<author-id>`
- 同一作者同类型只保留一份模板，更新时直接改原文件

## 字段

| 字段 | 必填 | 写什么 |
|---|---|---|
| `schema` | 是 | 固定为 `1` |
| `id` | 是 | `<type-id>/<author-id>`，与目录一致 |
| `type` | 是 | `{id, name}`，1 级分类 |
| `author` | 是 | `{id, name, platform, followers}`，2 级分类 |
| `source` | 是 | `url`、`title`、`published`、`duration_s`、`aspect`、`resolution`、`chapters` |
| `analysis` | 是 | `basis` 列出分析依据（页面元数据、封面、抽帧总览等），`confidence` 为 high / medium / low |
| `summary` | 是 | 一句话说清风格与类型，给用户选模板时看 |
| `description` | 是 | 一段话 3 到 5 句，说清画幅、节奏、版式、配色、素材与气质 |
| `tags` | 是 | 3 到 6 个检索标签 |
| `fit_scenarios` | 是 | 适合复现的内容场景 |
| `style` | 是 | 八项拆解：`narrative`、`rhythm`、`layout`、`color`、`typography`、`motion`、`sound`、`assets` |
| `replicate` | 是 | 正向复现要点，3 到 4 条，每条可执行 |
| `brand_injection` | 是 | `required` 恒为 `true`，写清 `logo`、`watermark`、`end_card`、`host`、`tokens` 五处品牌位 |
| `do_not_copy` | 是 | 禁止照抄项，至少 3 条，覆盖文案、素材、角色、标识 |

## 写模板的规矩

- 先看画面再写：至少抽 12 帧总览加封面，缺画面时把 `analysis.confidence` 标 `medium` 或 `low`，不编具体细节。
- 写观察到的结构，不写形容词堆砌。用“单条 20 到 40 秒”“底部居中单行字幕”这类可执行描述。
- 复现要点指向我们自己的品牌资产：LazyCat logo、Kivi 口播、品牌包 `theme.json` 的配色。
- 禁止照抄项写具体：栏目名、封面人物、原片截图、作者水印。
- 写完跑 `python scripts/style/style.py validate` 和 `python scripts/style/style.py index`。

## 骨架

```json
{
  "schema": 1,
  "id": "<type-id>/<author-id>",
  "type": { "id": "<type-id>", "name": "视频类型名" },
  "author": { "id": "<author-id>", "name": "作者名", "platform": "douyin", "followers": "" },
  "source": { "url": "", "title": "", "published": "", "duration_s": 0, "aspect": "9:16", "resolution": "720x1280", "chapters": 0 },
  "analysis": { "basis": ["页面元数据", "封面", "12帧抽帧总览"], "confidence": "high" },
  "summary": "一句话风格概括",
  "description": "一段话风格说明",
  "tags": [],
  "fit_scenarios": [],
  "style": {
    "narrative": "", "rhythm": "", "layout": "", "color": "",
    "typography": "", "motion": "", "sound": "", "assets": ""
  },
  "replicate": [],
  "brand_injection": {
    "required": true, "logo": "", "watermark": "", "end_card": "", "host": "", "tokens": ""
  },
  "do_not_copy": []
}
```
