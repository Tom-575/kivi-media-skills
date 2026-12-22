# 封面模板结构（schema 1）

封面模板是**图片生成提示词模板**：记录一套封面的构图、版式、配色、标题规则与 prompt 骨架。模板只写变量占位，不绑定品牌、文案与具体参考图内容。

## 路径与版本

- 模板路径 `templates/covers/<id>/v<N>.json`，`id` 固定为模板名（如 `knowledge-contrast`）。
- 同一模板迭代递增版本号，旧版保留；`show` / `generate` 可写 `id@v1` 指定版本，默认取最新。
- 索引 `templates/covers/index.json` 由 `scripts/cover/cover.py index` 生成。
- 参考图拆解的模板把参考封面放在同目录 `reference.<ext>`，在 `source` 中登记；参考图只作取证，不进 prompt 当素材。

## 字段

| 字段 | 写什么 |
|---|---|
| `schema` | 固定为 `1` |
| `id` | 模板 id，与目录名一致 |
| `name` | 模板中文名 |
| `summary` | 一句话说清画面长什么样、适合什么内容 |
| `status` | `ready`（可直接出图）或 `draft`（拆解中，缺字段） |
| `tags` | 检索标签数组 |
| `aspects` | `default` 默认画幅、`supported` 支持画幅、`resolutions` 各画幅出图尺寸 `宽x高` |
| `text_mode` | 固定 `model`：标题文字由图像模型直接生成 |
| `layout` | `zones[]` 分区（`zone`/`content`）、`subject` 主视觉、`whitespace` 留白、`readability` 可读性要求 |
| `typography` | `title_style` 主标题样式、`subtitle_style` 副标题样式、`max_title_chars` 各画幅标题字数上限、`highlight` 关键词高亮方式 |
| `palette` | `roles` 色彩角色、`mood` 明暗气质、`texture` 背景纹理 |
| `prompt` | `positive` 正向 prompt（含必需变量）、`aspect_notes` 各画幅构图补充（注入 `{{aspect_note}}`）、`optional_blocks[]` 可选片段（`var` + `text`，变量有值才追加）、`negative` 负向 prompt、`text_guard` 文字准确性约束 |
| `variables` | `required` 必填变量、`optional` 可选变量、`descriptions` 每个变量的中文说明 |
| `brand_slots` | 品牌位：`name` 栏目名位置、`logo` logo 位置、`watermark` 水印位置 |
| `source` | 内置写 `{"kind": "builtin"}`；参考图拆解写 `{"kind": "reference_image", "image": "reference.jpg", "reference": "来源说明"}` |
| `do_not_copy` | 禁止照抄项，至少 3 条 |

## 变量

- 内容变量：`{{content.title}}`、`{{content.subject}}`、`{{content.subtitle}}`、`{{content.bullets}}`、`{{content.tags}}`。
- 品牌变量：`{{brand.name}}`。
- 内建变量（脚本注入）：`{{aspect}}` 当前画幅、`{{aspect_note}}` 当前画幅的构图补充。
- `prompt.positive` 必须包含 `{{content.title}}` 与 `{{content.subject}}`；未在 `variables.required` / `variables.optional` 中声明的占位符校验报错。

## 写模板的规矩

- **标题逐字照写**：`text_guard` 明确要求画面中文笔画准确、逐字照写、不增删改字；`negative` 排除乱码、错别字、多余英文与水印。
- **主标题权重最高**：缩略图尺寸下标题可读；主体与标题不遮挡。
- **禁止纯文字/纯色底**：`layout.subject` 必须写清主视觉是什么；`do_not_copy` 至少含「纯文字封面」「纯色底封面」。
- **禁止硬编码**：不得写死品牌名、栏目名、具体标题文案、参考图里的人物/标识/配色字面量；一律变量占位。
- **参考图拆解**：只提炼构图、版式、配色、标题样式与文字气质，换掉原图人物、标识、文案；`source.reference_image` 记录取证来源。
- 写完跑 `python scripts/cover/cover.py validate` 与 `python scripts/cover/cover.py index`。
