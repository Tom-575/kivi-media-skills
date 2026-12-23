---
name: kivi-material
description: 素材层：给主题、信息源或 URL 时，主动找原文、官网、官方社媒账号与同主题报道，级联抓取视频、图片、截图、文章正文、HTML、纯文本等多形态素材，按模板 brief 过滤排序并记录缺口。收素材、找配图与出处、整理日报或热点素材时使用。
---

# Kivi Material：素材层

发现层给线索；素材层顺线索抓原文、官网、官方社媒与同主题来源，归档视频/图片/截图/文章/HTML/文本，发现层可插拔。

## 信源扩展（必做，不能只抓用户给的那一条）

不管输入是主题、关键词、信息源还是单个 URL，先扩展信源，再采集。每组至少产出可抓的链接（写进 `seeds.json` 的 `original_url` / `extra_links` / `media_urls`）：

1. **原始出处**：原文/官方公告/论文/官方博客/文档/仓库/Release/PR/Issue。
2. **官网**：首页、产品页、文档、定价、changelog、newsroom/press、帮助中心。
3. **官方社媒账号**：X/Twitter、微博、B站、YouTube、抖音、小红书、LinkedIn、公众号等官方账号的原帖与视频；先找到官方账号主页/帖子 URL，再用 `agent_reach` 或直链采集。
4. **同主题来源**：其他媒体报道、评测、访谈、数据/榜单、社区讨论（HN/Reddit/知乎/V2EX 等），用于交叉核对与补图/补视频。
5. **多形态素材**：文章正文、HTML、纯文本/引语/数据/时间线、图片、截图、视频、动图、文档；不要只收图片和视频。

做法：用可用的搜索/浏览工具或 `scripts/agent_reach.py`（`--provider agent_reach`，多渠道）按「实体名/产品名/事件名 + 官方/公告/发布/评测/演示/视频/账号名」多组查询；把命中的原始链接整理成 `seeds.json`（格式见 `references/providers.md`），再交给 `collect`。输入是 URL 时，先抓该页并顺外链/官方链接继续扩展；不要停在单页。

## 选材优先级

有模板时按 `--style`/`design/style-template.json` 的 `material_brief` 过滤、去重、排序、记 `coverage.gaps`；无模板图片短边 400px。brief 含 sources 优先级、六类 standard/content/avoid、图片短边下限、video 非「无」要求动态素材，以及画幅、动态占比、静图转运动、生成上限。

1. **门槛**：事实一致、原始出处、规格达标、主体与水印完整。
2. **动态潜力**：视频/录屏 > 动图 > 原图（含抽帧）> 整页截图 > 生成素材（仅 `generation_policy.allowed` 允许时）。
3. **镜头角色**：铺底用视频/动图；证据、原话、界面用原图/截图；截图兜底时裁掉外框与无关区。
4. **模板优先**：`material_brief` 已写优先级或某类 `standard: "无"` 时以模板为准；降级写 `coverage.gaps` 与 `notes.md`。

## 流程

1. **选发现层**：`skills/aihot/SKILL.md`（`--provider aihot` 或传链接）；项目内 Agent-Reach `python scripts/agent_reach.py`（关键词默认 `--provider agent_reach`，跨抖音/微博/小红书/B站/X/Reddit/YouTube/Web，直链写 `media_urls`）；`--provider last30days`（近 30 天社交/社区讨论，vendored 引擎，约 2–3 分钟）；外部种子 `--provider seeds`；只有链接直接传 URL；新源加 `scripts/material/providers/`（契约 `references/providers.md`）。
2. **采集**（完成：批次 `manifest.json` 与条目 `meta.json` 落盘）：
   ```bash
   python scripts/material/material.py collect <来源链接|关键词|原文URL> --workdir <wd> --style <模板id> --out assets/research
   ```
   抓 OG/正文图、视频、文章正文与 HTML、二级链接（GitHub/文档/演示/产品/视频页）；解析 HTML/JSON/iframe 中的 `.mp4/.webm/.mov/.m4v/.m3u8` 与 YouTube/Vimeo/X 嵌入，交 `yt-dlp`（YouTube/Vimeo/X/B站/HLS/直链）；无视频时 `ytsearch` 补 2 条（`--video-search 0` 关闭，`--search-query` 指定词）。默认 `--max-assets 12 --max-videos 4 --screenshot-min 1 --video-frames 3`；过滤短边过小图、同名留最大、按分辨率/画幅/动图排序后落 `assets/research/<批次>/<条目>/`（`meta.json`、`images/`、`videos/`、`screenshots/`、`texts/`：文章正文 `page-XX.txt` + 原始 `page-XX.html` + `seed.txt`）；批次 `manifest.json` 记 brief、来源链与 `coverage.gaps`。
3. **生成签名素材**（完成：`assets/generated/manifest.json` 记录每项路径/kind/source，必填项齐全）：
   ```bash
   python scripts/material/gen_assets.py --workdir <wd> [--force] [--use-model]
   ```
   `--use-model` 会先调用本地生图模型（`scripts/image/gen.py`，配置 `image.comfyui.base_url`，默认 zimage）生成缺失贴纸/短剧关键帧；服务未启动或失败时自动程序化兜底并在 manifest 标 `source`。模型服务启动脚本在 `E:\project\local_models\comfyui-image\start_image.bat`。
   按 `design/style-template.json` 的 `asset_manifest` 产出原始素材件：`generated_infographic`（方格纸底/便签纸/装饰件，**不要把整段文字和版式烘焙进 PNG**，排版交给 design 的 HTML/CSS 场景）、`generated_sticker`（白描边透明贴纸 PNG）、`generated_video`（带「AI 生成」角标的情景短剧）、`brand_presenter`。生图/视频模型未配置时用 Pillow + ffmpeg 程序化兜底并在 manifest 标 `source=procedural`；模型可用时优先用模型生成，程序化结果可替换。贴纸/便签/高亮要拆成独立透明图层，不能合成一张整图。
4. **看素材再筛**（完成：选定素材与待核实项写进 `notes.md`，逐项标来源类型：原始出处/官网/官方社媒/同主题/二手）：读 `brief`/`gaps`，先看 `texts/` 里的正文与 HTML 核对事实、数字、引语，再动态不足补视频或标“静图配推拉”，零素材换源或人工截图；按 `avoid`/`sources` 核对原文与数字；用 Read 看关键图，挑主视觉 1 + 证据图 1–2 + 可选视频 1；官方/二手分开，找不到标“待核实”；贴纸/信息图必须肉眼确认无文字遮挡、无大面积卡片盖住素材。信息源扩展不充分（只有一条来源、没有原文/官网/官方社媒/同主题）时回第 1 步补齐。
5. **交接**：写稿用 `kivi-script`；图文复用 `skills/beautiful-article/SKILL.md`（品牌 `kivi-brand`）；视频由 design 从同目录取图/视频/来源标注，生成素材的 `kind` 必须写进 `storyboard.json` 的 `media[].kind`。

**完成标准**：`manifest.json` 带 `brief`、每条线索有 `coverage` 与状态；每条线索已做信源扩展（原文/官网/官方社媒/同主题至少覆盖可得项），并归档 `texts/`、`images/`、`videos/`、`screenshots/` 中可得的多种形态；`coverage.gaps` 已处理或在 `notes.md` 说明；模板有 `asset_manifest` 时 `assets/generated/manifest.json` 必填项齐全；选定素材已核对来源；`notes.md` 写清选材、来源类型与待核实。

## 覆盖与边界

- `--backfill` 默认开启：无素材条目用 Agent-Reach 按标题补搜（最多 3 条）；空条目失败；`--strict-coverage` 要求至少一半条目有图/视频；社交截图优先项目内 Agent-Reach Profile，失败退回无登录 headless。
- `--stock-fallback` 默认开启：真实回填后仍无图/视频/截图的条目用 Pexels/Pixabay/Coverr 图库补空镜 b-roll（单独 `stock/`，标 `source_type=stock`，不计入证据覆盖，`gaps` 记缺真实素材）；未配密钥自动跳过，中文标题用 `--stock-query` 指定英文词。见 `references/providers.md`。
- 抓公开页面；登录墙/403/验证码退回截图或标失败。社交链接用 Agent-Reach 的图/视频直链与截图归档；X/Twitter 单条与官网嵌入优先 `yt-dlp`，需登录/地区限制时在缺口标明并提示 cookies 或 Agent-Reach 登录态；各源范围见 `references/providers.md`。
- **采集失败降级（禁止直接跳生成）**：单 URL 返回 0 条/403/验证码/空正文时，必须换 `agent_reach` 多源搜索、官方站点与官方社媒、同主题权威报道继续采集，并优先归档页面截图/官方配图/图表；仍缺的写入 `coverage.gaps` 与 `notes.md`。模板 `asset_manifest` 要求 `collected_*` 时，不得用生成图顶替；`pipeline.py design/pack` 与 `gen_assets.py` 会拦截缺失的真实素材。
- 素材记 `author/platform/license_note`：仅作创作参考与评论引用，保留来源链，不移除原作者水印；只交付证据包。
- `manifest.json` 每条记 `id/path/type/width/height/duration/page_url/captured_at`；`storyboard.json` 的 `media[].path` 指向已落盘文件（`validate_storyboard` 检查），缺素材回 `collect`；动态素材优先整段/裁片段，静图用 `beats` 的 `kenburns`/`pan`/`punch-in`。

## 导航

`references/providers.md`、`scripts/agent_reach.py`、`scripts/material/material.py`、`skills/aihot/SKILL.md`、`skills/kivi-script/SKILL.md`、`skills/beautiful-article/SKILL.md`
