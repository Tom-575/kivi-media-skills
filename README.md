# kivi-media-skills

Kivi 媒体生产 skill 包：把主题、链接或文案做成可发布的视频与图文。流程覆盖素材采集、写稿、品牌资产、风格模板、分镜、配音、多引擎渲染与质检。

## 结构

```text
SKILL.md                 总入口与阶段路由
skills/
  kivi-script/           口播稿撰写与锁定
  kivi-brand/            品牌资产包（logo、配色、字体、音色、口播图）
  kivi-style/            参考片提炼风格模板与模板库
  kivi-material/         素材层：级联抓原文、官网、截图、图片、视频
references/              各阶段指南与引擎说明
engines/                 引擎适配器与 registry.json
packs/                   场景类型、品牌模板、预设风格
templates/               风格模板库（按视频类型 / 作者两级分类）
scripts/                 流水线与各 skill 脚本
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
```

图文交付直接复用 `beautiful-article`；AI 新闻发现直接复用 `aihot` skill。

## 边界

- 风格模板只借风格结构，不照抄原片文案、素材、角色与水印，复现时注入自己的品牌元素。
- 素材层只抓公开页面，遇到登录墙或验证码退回截图或标记失败。
- 引擎依赖各自的运行环境，详见 `engines/` 与 `references/engines/`。
