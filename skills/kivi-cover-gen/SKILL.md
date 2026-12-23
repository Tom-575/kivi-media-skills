---
name: kivi-cover-gen
description: 图片生成式封面：按封面模板（知识科普高对比、科技快讯霓虹、产品发布棚拍、萌系角色预告、白底杂志体大字，或参考封面拆解入库的模板）拼装 prompt，调本地生图服务出含标题文字的封面图，支持 16:9/9:16/3:4 与品牌变量注入。用户要 AI 生成封面/缩略图、套封面模板、把参考封面拆成模板、批量出封面时使用；复刻真实素材封面用 kivi-cover-reuse，视频风格模板用 kivi-video-style-reuse。
---

# Kivi Cover Gen：图片生成式封面

用图像模型直接生成含标题文字的封面图。模板只保存构图、版式、配色与 prompt 骨架；品牌名、标题、主体全部是变量，生成时注入。

## 输入

| 来源 | 取什么 |
|---|---|
| 封面模板 | `templates/covers/<id>/v<N>.json`（`cover.py list` 查看；默认最新版，可写 `id@v1`） |
| 内容 | 主标题（必填）、主视觉主体（必填）、可选副标题/要点/角标 |
| 品牌包 | `brand/<系列>/brand.json` 的 `name`（`--brand` 或 workdir/meta.json 的 `brand`） |
| 项目目录 | 可选 `--workdir <wd>`：从 `meta.json` 取标题/画幅/品牌，产物写 `<wd>/cover/` |

## 流程一：套模板出封面

1. **选模板**：`python scripts/cover/cover.py list`，按内容题材选（知识科普 → `knowledge-contrast`，AI/科技资讯 → `tech-news-flash`，新品/开箱 → `product-launch`，萌系/虚拟主播 → `cute-mascot`，科技评论/深度文章/公众号封面 → `paper-editorial-serif`），不确定给 2-3 个候选让用户挑。完成：模板 id 与画幅确定。
2. **一次问齐**：主标题（必填，不超模板 `max_title_chars`）、主视觉主体（必填）、副标题/要点/角标（可选）、品牌名（可选）、画幅（默认模板 `aspects.default`）。完成：必填项齐全。
3. **预览 prompt**：`python scripts/cover/cover.py generate --template <id> --title "..." --subject "..." [--subtitle ...] [--tags ...] [--brand ...] [--workdir <wd>]`，不加 `--yes` 只写 `cover/prompt.md` 与 `cover/cover.json`。完成：检查 prompt 里标题逐字、主体清晰、无残留占位符。
4. **生图**：确认后加 `--yes` 执行；产物 `cover/<id>-<画幅>.png`，`cover/cover.json` 记录模型/种子/prompt/图片路径。完成：命令退出 0，图片文件存在。
5. **检查成片**：打开图片核对：标题逐字正确无错字、主体完整不被标题遮挡、主标题缩略图可读、品牌位在安全区。错字或遮挡 → 调 prompt 或加 `--seed` 换种子重出，不交付带错字的封面。完成：标题正确且观感确认。

## 流程二：参考封面拆解入库

1. **取证**：看参考封面图，记下画幅、分区构图（主视觉/标题/角标/品牌位）、主视觉类型、标题字体与描边/高亮、配色与背景纹理、文字气质。完成：各维度有具体描述，不写「同参考图」。
2. **建草稿**：`python scripts/cover/cover.py extract --image <参考封面> --id <小写id> --name "<中文名>" [--reference "<来源>"]`，复制参考图到模板目录并生成 `v1.json` 草稿。完成：草稿文件与 reference 图落盘。
3. **填模板**：按 `templates/covers/_schema.md` 填全 `layout`、`typography`、`palette`、`prompt`（`positive` 含 `{{content.title}}` 与 `{{content.subject}}`，按画幅写 `aspect_notes`）、`do_not_copy`；`status` 改 `ready`；换掉原图人物/标识/文案，只借构图与版式语言。完成：无空字段、无硬编码品牌名。
4. **校验入库**：`python scripts/cover/cover.py validate <id>` 与 `python scripts/cover/cover.py index`；把一句话概括交用户确认。完成：校验无 error、`index.json` 更新。

## 硬规则

- **标题逐字照写**：`text_guard` 与 `negative` 必须约束笔画准确、不增删改字；成片标题有错字一律重出。
- **主视觉必须有**：禁止纯文字封面、纯色底封面；主体与标题互不遮挡。
- **模板禁硬编码**：不写死品牌名、栏目名、具体标题、参考图人物/标识；变量用 `{{content.*}}`、`{{brand.name}}`、`{{aspect}}`、`{{aspect_note}}`。
- **标题字数守上限**：超过 `typography.max_title_chars[画幅]` 脚本拒绝，缩短标题或换模板。
- **预览后再生图**：默认只渲染 prompt，加 `--yes` 才调用生图；本地服务失败先查 `python scripts/image/gen.py check`。
- **只对看过的下结论**：成片标题正确性、主体完整性、观感必须打开图片确认后再说完成。

## 命令

```bash
python scripts/cover/cover.py list
python scripts/cover/cover.py show knowledge-contrast
python scripts/cover/cover.py generate --template tech-news-flash --title "GPT-6 发布" --subject "一块发光的 AI 芯片" --tags "快讯" --brand lazy_cat --workdir <wd>
python scripts/cover/cover.py generate --template tech-news-flash --title "GPT-6 发布" --subject "一块发光的 AI 芯片" --workdir <wd> --yes
python scripts/cover/cover.py extract --image reference.jpg --id my-cover --name "我的封面"
python scripts/cover/cover.py validate && python scripts/cover/cover.py index
```

## 导航

- 模板结构与字段 → `../../templates/covers/_schema.md`、`../../templates/covers/index.json`
- 生图后端 → `../../scripts/image/gen.py`（`python scripts/image/gen.py check`）
- 真实素材封面复刻 → `../kivi-cover-reuse/SKILL.md`
- 视频风格模板 → `../kivi-video-style-reuse/SKILL.md`
