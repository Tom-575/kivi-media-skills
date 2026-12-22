# kivi-media-skills

Kivi 媒体生产 skill 包：把主题、链接或文案做成可发布的视频与图文。流程覆盖素材采集、写稿、品牌资产、风格模板、分镜、配音、多引擎渲染与质检。项目自包含，除引擎外默认装好。

## 快速开始

```bash
# 1. 安装非引擎部分（Python 依赖、默认配置、默认引擎 remotion-sticker / garden-skills / web-video-presentation）
python scripts/setup_env.py --install

# 2. 按需安装更多引擎（git clone 到 engines/<id>/upstream；离线用 --source <本地仓库目录>）
python scripts/engines.py install fframes web-video-presentation
python scripts/engines.py list

# 3. 查看/修改后端配置（默认：TTS=edge 免费线上；数字人/生图/视频为空，需自己配置）
python scripts/config.py show
python scripts/config.py set tts.backend qwen3tts
python scripts/config.py set avatar.backend longcat
```

`web-video-presentation` 是内置引擎（无需下载），依赖 edge-tts、ffmpeg、Chromium，`--install` 时一并检查。

## 后端配置

配置文件 `~/.kivi-media/config.json`（`KIVI_WORKSPACE` 可改根目录），环境变量优先。

| 能力 | 默认 | 可选后端 |
|---|---|---|
| TTS | `edge`（免费线上，无需密钥） | `qwen3tts`（本地 Qwen3-TTS）、`bailian`（云端） |
| 数字人 | 空 | `longcat`（本地 LongCat-Video-Avatar，ComfyUI） |
| 图像生成 | 空 | `comfyui`（本地 ComfyUI 桥接服务） |
| 视频生成 | 空 | 自己配置 |
| 默认品牌 | 空 | 品牌包名（如 `lazy_cat`）；新项目未传 `--brand` 时自动绑定，音色与视觉资产一起生效 |

本地 Qwen3-TTS / LongCat / 生图服务都在 `E:\project\local_models`，配置命令见 `references/voice/guide.md`、`references/avatar/guide.md`、`references/engines/asset-helpers.md`。

## 结构

```text
SKILL.md                 总入口与阶段路由
skills/
  kivi-script/           口播稿撰写与锁定
  kivi-brand/            品牌资产包（logo、配色、字体、音色、口播图）
  kivi-design/           design 阶段：STYLE.md 与 storyboard.json
  kivi-video-style-reuse/ 参考片提炼风格模板与模板库
  kivi-cover-gen/        图片生成式封面（模板库 templates/covers/）
  kivi-material/         素材层：级联抓原文、官网、截图、图片、视频
  aihot/                 内置：AIHOT 新闻发现
  beautiful-article/     内置：单文件 HTML 图文交付
references/              各阶段指南与引擎说明
engines/                 引擎适配器、registry.json 与按需下载的 upstream/
packs/                   场景类型、品牌模板、预设风格
templates/               风格模板库（按视频类型 / 作者两级分类）
scripts/                 流水线、安装、配置与各 skill 脚本
tests/                   框架冒烟测试
```

## 常用命令

```bash
# 查看流水线状态
python scripts/pipeline.py status --workdir <workdir>

# 素材采集：日报链接 / 事件链接 / 关键词 / 外部 seeds
python scripts/material/material.py collect "<url-or-keyword>" --workdir <workdir>
python scripts/material/material.py list --workdir <workdir>

# 风格模板
python scripts/style/style.py list
python scripts/style/style.py show weekly-ai-roundup/chanpinjun
python scripts/style/style.py apply weekly-ai-roundup/chanpinjun --workdir <workdir>

# 生图（需先配置 image 后端）
python scripts/image/gen.py --prompt "一位白衣剑仙立于云海之巅" --out out.png
```

## 边界

- 风格模板只借风格结构，不照抄原片文案、素材、角色与水印，复现时注入自己的品牌元素。
- 素材层只抓公开页面，遇到登录墙或验证码退回截图或标记失败。
- 引擎依赖各自的运行环境，详见 `engines/` 与 `references/engines/`。
