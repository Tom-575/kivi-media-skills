---
name: kivi-material
description: 素材层：把链接、事件、主题或关键词级联抓成带来源链的素材包（原文、官网、截图、图片、视频），按风格模板 brief 过滤排序、记录缺口。给主题/链接收素材、找配图与出处、整理日报或热点素材时使用。
---

# Kivi Material：素材层

发现层给线索；素材层顺链接抓原文、官网、截图、图片、视频并归档，发现层可插拔。

## 选材优先级

有模板时按 `--style`/`design/style-template.json` 的 `material_brief` 过滤、去重、排序、记 `coverage.gaps`；无模板图片短边 400px。brief 含 sources 优先级、六类 standard/content/avoid、图片短边下限、video 非「无」要求动态素材，以及画幅、动态占比、静图转运动、生成上限。

1. **门槛**：事实一致、原始出处、规格达标、主体与水印完整。
2. **动态潜力**：视频/录屏 > 动图 > 原图（含抽帧）> 整页截图 > 生成素材（仅 `generation_policy.allowed` 允许时）。
3. **镜头角色**：铺底用视频/动图；证据、原话、界面用原图/截图；截图兜底时裁掉外框与无关区。
4. **模板优先**：`material_brief` 已写优先级或某类 `standard: "无"` 时以模板为准；降级写 `coverage.gaps` 与 `notes.md`。

## 流程

1. **选发现层**：`skills/aihot/SKILL.md`（`--provider aihot` 或传链接）；项目内 Agent-Reach `python scripts/agent_reach.py`（关键词默认 `--provider agent_reach`，跨抖音/微博/小红书/B站/X/Reddit/YouTube/Web，直链写 `media_urls`）；外部种子 `--provider seeds`；只有链接直接传 URL；新源加 `scripts/material/providers/`（契约 `references/providers.md`）。
2. **采集**（完成：批次 `manifest.json` 与条目 `meta.json` 落盘）：
   ```bash
   python scripts/material/material.py collect <来源链接|关键词|原文URL> --workdir <wd> --style <模板id> --out assets/research
   ```
   抓 OG/正文图、视频与二级链接（GitHub/文档/演示/产品/视频页）；解析 HTML/JSON/iframe 中的 `.mp4/.webm/.mov/.m4v/.m3u8` 与 YouTube/Vimeo/X 嵌入，交 `yt-dlp`（YouTube/Vimeo/X/B站/HLS/直链）；无视频时 `ytsearch` 补 2 条（`--video-search 0` 关闭，`--search-query` 指定词）。默认 `--max-assets 12 --max-videos 4 --screenshot-min 1 --video-frames 3`；过滤短边过小图、同名留最大、按分辨率/画幅/动图排序后落 `assets/research/<批次>/<条目>/`（`meta.json`、`images/`、`videos/`、`screenshots/`）；批次 `manifest.json` 记 brief、来源链与 `coverage.gaps`。
3. **看素材再筛**（完成：选定素材与待核实项写进 `notes.md`）：读 `brief`/`gaps`，动态不足补视频或标“静图配推拉”，零素材换源或人工截图；按 `avoid`/`sources` 核对原文与数字；用 Read 看关键图，挑主视觉 1 + 证据图 1–2 + 可选视频 1；官方/二手分开，找不到标“待核实”。
4. **交接**：写稿用 `kivi-script`；图文复用 `skills/beautiful-article/SKILL.md`（品牌 `kivi-brand`）；视频由 design 从同目录取图/视频/来源标注。

**完成标准**：`manifest.json` 带 `brief`、每条线索有 `coverage` 与状态；`coverage.gaps` 已处理或在 `notes.md` 说明；选定素材已核对来源；`notes.md` 写清选材与待核实。

## 覆盖与边界

- `--backfill` 默认开启：无素材条目用 Agent-Reach 按标题补搜（最多 3 条）；空条目失败；`--strict-coverage` 要求至少一半条目有图/视频；社交截图优先项目内 Agent-Reach Profile，失败退回无登录 headless。
- 抓公开页面；登录墙/403/验证码退回截图或标失败。社交链接用 Agent-Reach 的图/视频直链与截图归档；X/Twitter 单条与官网嵌入优先 `yt-dlp`，需登录/地区限制时在缺口标明并提示 cookies 或 Agent-Reach 登录态；各源范围见 `references/providers.md`。
- 素材记 `author/platform/license_note`：仅作创作参考与评论引用，保留来源链，不移除原作者水印；只交付证据包。
- `manifest.json` 每条记 `id/path/type/width/height/duration/page_url/captured_at`；`storyboard.json` 的 `media[].path` 指向已落盘文件（`validate_storyboard` 检查），缺素材回 `collect`；动态素材优先整段/裁片段，静图用 `beats` 的 `kenburns`/`pan`/`punch-in`。

## 导航

`references/providers.md`、`scripts/agent_reach.py`、`scripts/material/material.py`、`skills/aihot/SKILL.md`、`skills/kivi-script/SKILL.md`、`skills/beautiful-article/SKILL.md`
