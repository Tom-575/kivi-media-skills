---
name: kivi-material
description: 素材层导航——把日报链接、事件、主题关键词或外部线索级联抓成可用的素材包（原文、官网、截图、图片、视频），带来源链归档并交给写稿、图文和视频设计。用户只给主题或链接要收集素材、要给文章或视频找配图和原文出处、要整理 AIHOT 日报或热点事件素材时使用；只查 AI 新闻用 aihot，写稿用 kivi-script，做图文用 beautiful-article。
---

# Kivi Material：素材层

发现层负责告诉你有这件事和原文在哪，素材层负责顺着链接把原文、官网、截图、图片、视频抓回来并归档。两者分开，换搜索引擎只换发现层。

## 流程

1. **选发现层**
   - AI 新闻、日报、热点事件、AI 关键词 → 直接复用 `repos/khazix-skills/aihot/SKILL.md` 的接口，脚本内置 `aihot` provider。
   - 非 AI 主题或需要社区讨论 → 先用外部工具（last30days、agent-reach、deep-research 等）产出种子 JSON，再走 `--provider seeds`；也可以在 `scripts/material/providers/` 加模块，契约见 `references/providers.md`。
   - 手里只有几个链接 → 直接传 URL，走 `direct`。
2. **采集**
   ```bash
   python scripts/material/material.py collect <日报链接|事件链接|关键词|原文URL> --workdir <wd> --out assets/research
   python scripts/material/material.py collect --provider seeds --seeds seeds.json --workdir <wd> --batch <批次名>
   ```
   脚本会进入 `original_url`，抓 OG 图、正文图片、内嵌视频与二级链接（GitHub、文档、视频页等），打不开时用无头浏览器截图兜底。产物在 `assets/research/<批次>/<条目>/`，含 `meta.json`、`images/`、`videos/`、`screenshots/`，批次级 `manifest.json` 记录完整来源链。
3. **看素材再筛**
   - 用 Read 看 `manifest.json` 和关键图片、截图，按条目挑 1 张主视觉、1 到 2 张证据图、可选 1 段视频。
   - 标题、数字、日期回原文核对；官方源与二手报道分开标；找不到原文的标“待核实”。
   - 把选定素材、待核实项和来源授权备注写进批次目录的 `notes.md`。
4. **交接**
   - 写稿：`kivi-script` 从 `assets/research/<批次>/` 取事实与素材。
   - 图文：直接复用 `repos/garden-skills/skills/beautiful-article/SKILL.md`，素材目录作为它的输入，品牌元素按 `kivi-brand` 注入。
   - 视频：design 阶段从同一素材目录取图、视频和来源标注。

**完成标准**：`manifest.json` 存在且每条线索有采集状态；选定素材已核对来源；`notes.md` 写清选了什么、哪些待核实。

## 边界

- 只抓公开页面。登录墙、403、验证码不绕过，退回截图或标失败。
- 社交平台链接（X、公众号等）默认截图，不强行抓取。
- 素材只作创作参考与评论引用，保留来源链；AIHOT 数据的使用范围见 `references/providers.md` 的权限说明。
- 不在这里写文案、不排版、不生成图片，素材层只交付证据包。

## 导航

- 发现层契约与新增 provider → `references/providers.md`
- 脚本 → `scripts/material/material.py`（`collect` / `providers` / `list`）
- 写稿 → `skills/kivi-script/SKILL.md`
- 图文交付 → `repos/garden-skills/skills/beautiful-article/SKILL.md`
