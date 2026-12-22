---
name: kivi-media
description: 把主题、文案或素材做成可发布的成片视频——口播、知识讲解、科普、产品宣传、故事。用户要给一条完整视频、只做其中某阶段（配音、数字人、包装、渲染）、换风格重做、接着做旧项目或批量做系列时使用；只写稿用 kivi-script，只建品牌资产包用 kivi-brand，只做分镜与风格设计用 kivi-design，只提炼或选风格模板用 kivi-video-style-reuse，只做封面复刻用 kivi-cover-reuse，只做图片生成封面用 kivi-cover-gen，只收素材用 kivi-material。
---

# Kivi Media：把内容做成成片

一条阶段化流水线，阶段之间只通过项目目录（workdir）交接。每个阶段落盘、可单独重跑，断了用 `scripts/status.py` 接着做。

## 阶段

| 阶段 | 做什么 | 用户给什么 | 产物 | 读哪份 |
|---|---|---|---|---|
| 0 script | 写稿、审稿、锁定 | 主题/链接/素材，或现成文案 | `copy.txt`、`script.json`、`copy.sha256` | `skills/kivi-script/SKILL.md` |
| 1 brand | 系列品牌包（系列首次） | 人设图、Q 版、音色、视觉规范 | `brand/<系列>/` | `skills/kivi-brand/SKILL.md` |
| 2 voice | 配音 + 逐词时间 | 音色（品牌包或样本） | `out/merged.wav`、`out/words.json` | `references/voice/guide.md` |
| 3 avatar | 数字人视频（可跳过） | 口播图（品牌包） | `avatar/final_avatar.mp4`、`voice_final.wav`、`words_final.json` | `references/avatar/guide.md` |
| 4 design | 分镜与风格设计 | 风格（一个词/参考片/模板/随机） | `design/storyboard.json`、`STYLE.md`、`design/style-template.json` | `skills/kivi-design/SKILL.md`、`skills/kivi-video-style-reuse/SKILL.md`、`references/design/guide.md` |
| 5 pack | 选引擎、翻译分镜、渲染 | — | `package/` 引擎工程、`package/out/main.mp4` | `references/packaging/guide.md` |
| 6 qc | 质检与交付 | — | `final/`、`PRODUCTION_LOG.md` | `references/packaging/guide.md` |

引擎需要人物层才跑 avatar；纯白板/动效引擎可跳过。只给主题、日报链接或事件链接时，先走 `skills/kivi-material/SKILL.md` 把素材抓进 `assets/research/`，再进 script。

## 开始之前

先判断范围，再动手：

- **只有主题/文案/素材，要成片** → 从 script 走到 qc。
- **有参考片或要套模板** → 先跑 `skills/kivi-video-style-reuse` 选模板或提炼新模板，再进 design（`skills/kivi-design`）。
- **只有主题或链接、缺素材** → 先跑 `skills/kivi-material` 级联抓原文与媒体，再进 script。
- **只要其中一段**（只配音、只要人物视频、只做包装、只写稿、只建品牌包）→ 只做那一段，做完交付。
- **以前做过** → `python scripts/status.py --workdir <目录>` 看 `stage` 和 `next`，从断点接着做。
- **多条系列视频** → 先建一次品牌包，之后每条只跑 script → voice → avatar → design → pack → qc。

## 一次问齐

完整流程开头一次问清，不要每阶段回头打断：

1. **文案**：有现成稿就直接用，不重写；只有主题就交给 `kivi-script`。
2. **品牌资产**：口播图、Q 版贴纸、音色（样本或描述）、Logo/水印；缺的交给 `kivi-brand`。
3. **人物层**：要则给口播图和动作幅度（小/中/大）；不要则选不需要人物层的引擎。
4. **风格**：一个词、参考片（说明像哪几层：动效/节奏/版式/配色/元素）或交给设计层定。
5. **规格**：横屏 16:9 1080p（默认）或竖屏，目标时长。
6. **试听**：配音做完要不要先停下来听（建议要）。

## 命令

```bash
python scripts/pipeline.py init --title "标题" --copy copy.txt --brand kivi
python scripts/pipeline.py script --workdir <wd> --approve "用户确认原话"
python scripts/pipeline.py brand --workdir <wd>
python scripts/pipeline.py design --workdir <wd>
python scripts/pipeline.py pack --workdir <wd> --engine whiteboard-teacher
python scripts/status.py --workdir <wd>
python scripts/engines.py list
```

阶段产物不满足时脚本返回非零并给出 `next`，照做即可。`pipeline.py all --workdir <wd>` 顺序执行已接入的阶段。各阶段的接入槽位是 `scripts/<stage>/run.py`。

## 停下来等用户

必须停的节点：缺品牌资产或密钥；**文案审稿**（script 结束，必停）；提交数字人生成前（报段数与费用）；风格静帧/分镜确认（全量渲染前）；同一段补救 2 次仍异常。完整表与审批记录格式见 `references/gates.md`。

## 贯穿规矩

- **文案锁定**：`script` 审稿通过后 `copy.sha256` 锁定；配音、字幕、画面台词一律照原文，发现可疑处在交付时提，不擅自改。
- **不改原声、不改图片**：音频只由配音阶段生成，不调速不手工改；图片只等比裁剪。
- **零费用默认**：TTS 默认免费线上 edge-tts；数字人/生图/视频后端默认留空、自己配置（可配本地 Qwen3-TTS、LongCat、ComfyUI）；云端付费后端只在用户明确选择时启用。
- **开箱即用**：除引擎外默认装好（`python scripts/setup_env.py --install`）；引擎按需下载（`python scripts/engines.py install <id>`），默认装 remotion-sticker。
- **花钱先预览**：会花钱或耗时的操作默认只预览，加 `--yes` 才执行；预计费用/时长先告诉用户。
- **断点续跑**：每阶段以产物 + 输入哈希判断是否跳过；先 `status.py`，不从头来。
- **风格可套模板，画面不照抄**：模板只给结构、节奏、版式语言；品牌元素与具体画面每条重做，禁止复用原片素材、文案、角色与标识。
- **只对看过量过的下结论**：数据核对过的说“已核对”，音色、口型、节奏听感明确交给用户。
- **交付前清理**：`python scripts/cleanup.py --workdir <wd> --yes` 只删可免费重生成的文件。

## 交付时怎么说

先给结论（成片路径、时长、尺寸、费用），再给各阶段一两行结果、质检数据、需要用户自己确认的听感/观感项、清理结果。模板见 `references/pipeline.md` 末节。

## 目录与导航

- 项目目录契约、阶段交接、改了什么重做什么 → `references/pipeline.md`
- 范围、场景与引擎选择 → `references/routing.md`
- 分镜与风格设计 → `skills/kivi-design/SKILL.md`；STYLE.md 模板与示例 → `skills/kivi-design/references/`
- 风格模板提炼与选用 → `skills/kivi-video-style-reuse/SKILL.md`；模板库 → `templates/`
- 封面复刻 → `skills/kivi-cover-reuse/SKILL.md`；图片生成封面 → `skills/kivi-cover-gen/SKILL.md`（模板库 `templates/covers/`）；动效原语词表 → `packs/motion-kit.json`
- 素材采集与归档 → `skills/kivi-material/SKILL.md`；产物 → `assets/research/`；项目内 Agent-Reach → `scripts/agent_reach.py`（`vendor/agent-reach/`）
- 闸门与审批 → `references/gates.md`
- 各引擎能力与安装 → `references/engines/`
- 后端配置（TTS / 数字人 / 生图 / 视频）→ `python scripts/config.py show`；说明见 `README.md`
- 脚本 → `scripts/`；引擎适配器 → `engines/`；场景词表与模板 → `packs/`
