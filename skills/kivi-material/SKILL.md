---
name: kivi-material
description: 素材层导航——把链接、事件、主题关键词或外部线索级联抓成可用的素材包（原文、官网、截图、图片、视频），按风格模板的采集标准过滤排序并记录覆盖缺口，带来源链归档后交给写稿、图文和视频设计。用户只给主题或链接要收集素材、要给文章或视频找配图和原文出处、要整理日报或热点事件素材时使用；发现层按需引用信息源 skill（如 skills/aihot/SKILL.md），写稿用 kivi-script，做图文用 beautiful-article。
---

# Kivi Material：素材层

发现层负责告诉你有这件事和原文在哪，素材层负责顺着链接把原文、官网、截图、图片、视频抓回来并归档。发现层是可插拔信息源，不绑定某一个；换信息源只换发现层。

## 按风格采集

有风格模板（`kivi-video-style-reuse` 产出的模板）时，采集前先生成 brief，脚本按 brief 过滤、去重、排序并记缺口；没有模板时用默认阈值（图片短边 400px）：

- 模板来源：`--style <模板id>`，或 workdir 已有 `design/style-template.json` 时自动读取。
- 读 `material_brief`：`sources` 来源优先级；`image` / `video` / `screenshot` / `text` / `article` / `website` 六类的 `standard`（规格与数量）、`content`（要什么）、`avoid`（不要什么）。`image.standard` 里的「短边 ≥ Npx」作为图片过滤下限；`video.standard` 非「无」时要求每条至少采到动态素材。
- 读 `material_strategy` 与 `generation_policy`：画幅方向、动态素材目标占比、素材类型、静图如何动、真实素材优先与生成上限。
- brief 写进 `manifest.json`，覆盖情况写进每条 `coverage`（含 `gaps`）。

## 交接给 design/pack

- `assets/research/manifest.json` 的每条素材记录 `id/path/type(图片|视频|截图|链接)/width/height/duration/page_url/captured_at`。
- `storyboard.json`（version 3）的 `media[].path` 必须指向 `assets/research/` 下已落盘的真实文件；`validate_storyboard` 会检查文件存在。缺素材时回 `material.py collect` 补采，不允许 design/pack 拿纯文字/占位图凑数。
- 动态素材（录屏/视频）优先整段或裁片段作为全屏底；静态图在 storyboard 中用 `beats` 的 `kenburns`/`pan`/`punch-in` 补运动。

## 流程

1. **选发现层（任选其一）**
   - 已有信息源 skill：如 `skills/aihot/SKILL.md`（AI 新闻、日报、热点事件），按它的接口拿条目与原文链接；脚本可用 `--provider aihot` 调同一发现层，也可直接传它的链接。
   - 项目内 Agent-Reach：`python scripts/agent_reach.py`（独立运行环境与持久化登录态在 `vendor/agent-reach/`，不读全局 `~/.agent-reach`）。关键词默认自动走 `--provider agent_reach`，跨抖音/微博/小红书/B站/X/Reddit/YouTube/Web 搜社交媒体素材；结果里的图片/视频直链会写入 `media_urls` 并直接下载，不再只靠原文页。
   - 外部工具（last30days、deep-research 等）产出种子 JSON，走 `--provider seeds`。
   - 手里只有几个链接 → 直接传 URL。
   - 需要新的信息源 → 在 `scripts/material/providers/` 加模块，契约见 `references/providers.md`。
2. **采集**
   ```bash
   python scripts/material/material.py collect <来源链接|关键词|原文URL> --workdir <wd> --style <模板id> --out assets/research
   python scripts/material/material.py collect --provider seeds --seeds seeds.json --workdir <wd> --batch <批次名>
   python scripts/material/material.py collect "Gemini Helium" --provider agent_reach --workdir <wd> --style <模板id>
   ```
   脚本进入 `original_url`，抓 OG 图、正文图片（含 `srcset` 最大图、懒加载图）、内嵌视频与二级链接（GitHub、文档、视频页等）；过滤短边过小的图、同名不同分辨率只留最大、按分辨率/画幅方向/是否动图排序取前 N。默认 `--max-assets 12 --max-videos 4`，并对每条至少补 `--screenshot-min 1` 张整页截图；截图会做空白/低方差检测，原文页截到白页时自动退到 `aihot_url` 条目页。下载到的视频默认用 `--video-frames 3` 抽 3 帧写入 `images/`（带 `from_video`），解决 fframes/静态渲染器不能直接播视频时无图可用。产物在 `assets/research/<批次>/<条目>/`，含 `meta.json`、`images/`、`videos/`、`screenshots/`，批次级 `manifest.json` 记录 brief、来源链与每条 `coverage.gaps`。
3. **看素材再筛**
   - 先读 `manifest.json` 的 `brief`（含 `material_brief` 六类标准）与每条 `coverage.gaps`：动态占比低于模板目标就补录屏/视频或标“静图配推拉”，零素材条目换来源或人工截图。
   - 按 `material_brief` 的 `avoid` 剔除素材，按 `sources` 优先级找原文；`text`/`article` 核对数字与专名。
   - 用 Read 看关键图片、截图，按条目挑 1 张主视觉、1 到 2 张证据图、可选 1 段视频。
   - 标题、数字、日期回原文核对；官方源与二手报道分开标；找不到原文的标“待核实”。
   - 把选定素材、待核实项和来源授权备注写进批次目录的 `notes.md`。
4. **交接**
   - 写稿：`kivi-script` 从 `assets/research/<批次>/` 取事实与素材。
   - 图文：直接复用内置的 `skills/beautiful-article/SKILL.md`，素材目录作为它的输入，品牌元素按 `kivi-brand` 注入。
   - 视频：design 阶段从同一素材目录取图、视频和来源标注。

**完成标准**：`manifest.json` 存在且带 `brief`、每条线索有 `coverage` 与采集状态；`coverage.gaps` 已逐条处理或在 `notes.md` 说明；选定素材已核对来源；`notes.md` 写清选了什么、哪些待核实。

## 边界

- 只抓公开页面。登录墙、403、验证码不绕过，退回截图或标失败。
- 社交平台链接（X、微博、抖音、小红书、公众号等）用 Agent-Reach 搜结果里的图片/视频直链并截图归档；不绕过登录和验证码。社交素材只作创作参考与评论引用，保留作者与来源链。
- 素材只作创作参考与评论引用，保留来源链；各信息源的使用范围见对应 skill 与 `references/providers.md` 的权限说明。
- 不在这里写文案、不排版、不生成图片，素材层只交付证据包。

## 导航

- 发现层契约与新增 provider → `references/providers.md`
- 项目内 Agent-Reach 入口 → `../../scripts/agent_reach.py`；迁移说明见 `../../vendor/agent-reach/README.md`
- 信息源 skill 示例 → `skills/aihot/SKILL.md`
- 脚本 → `scripts/material/material.py`（`collect` / `providers` / `list`）
- 写稿 → `skills/kivi-script/SKILL.md`
- 图文交付 → `skills/beautiful-article/SKILL.md`
## 覆盖门禁与归属

- 默认启用 `--backfill`：完全没有素材的条目自动用 Agent-Reach 按标题补搜（最多 3 条）。
- 空条目（无图、无视频、无截图）会直接失败；`--strict-coverage` 额外要求至少一半条目有图片/视频，否则失败。
- 社交平台截图优先尝试项目内 Agent-Reach 的持久化浏览器 Profile（`vendor/agent-reach/home/.agent-reach/browser/profile`），失败再退回无登录 headless。
- 每条素材记录 `author`、`platform`、`license_note`：仅作创作参考与评论引用，保留来源链，不移除原作者水印。
