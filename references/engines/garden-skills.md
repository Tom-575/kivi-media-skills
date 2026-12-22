# 引擎：garden-skills 工具集

把 [ConardLi/garden-skills](https://github.com/ConardLi/garden-skills) 整套仓库作为一个引擎安装：仓库只存一份（`engines/garden-skills/upstream/`），里面的每个技能按需调用，不再拆成多个重复的引擎目录。

- **类型**：toolkit（跨引擎工具集；其中 `motion-showreel` 可作渲染引擎）
- **需要人物层**：否
- **上游**：`engines/garden-skills/upstream`（`python scripts/engines.py install garden-skills`）
- **依赖**：Node 18+、Chrome/Chromium、ffmpeg（`motion-showreel` 首次用 `scripts/setup.sh` 装 Playwright）
- **提供**：`motion.showreel`、`render.chrome`、`audio.timeline`、`style.library`、`audio.sfx`、`audio.mix`、`audio.master`、`asset.image`、`asset.diagram`、`doc.article`
- **支持场景类型**（`motion-showreel`）：title、bigNumber、comparison、checklist、bulletList、diagram、timeline、image、quote、cta、custom

## 仓库里有什么

| 工具 | 类型 | 用途 | 说明文档 |
|---|---|---|---|
| `motion-showreel` | render | 代码动效短片（HTML/Canvas/WebGL + 截帧），最长 20 分钟 | `references/engines/motion-showreel.md` |
| `sound-studio` | audio | 音效/BGM 合成、混音、闪避、响度母带 | `references/engines/sound-studio.md` |
| `gpt-image-2` | asset | 图像生成/编辑 | `references/engines/asset-helpers.md` |
| `figure-studio` | asset | 架构图/流程图/时序图 | `references/engines/asset-helpers.md` |
| `beautiful-article` | doc | 单文件 HTML 图文文章（已内置 `skills/beautiful-article/`） | `skills/beautiful-article/SKILL.md` |
| `web-video-presentation` | delivery | 点击驱动网页演示（本包同名内置引擎优先） | `references/engines/web-video-presentation.md` |
| `web-design-engineer` | design | 网页/界面设计 | `upstream/skills/web-design-engineer/SKILL.md` |
| `kb-retriever` | kb | 本地知识库检索 | `upstream/skills/kb-retriever/SKILL.md` |

## 适配器

```bash
python engines/garden-skills/adapter.py check
python engines/garden-skills/adapter.py tools             # 列出工具与各自 SKILL.md 路径
python engines/garden-skills/adapter.py plan --workdir <wd>
python engines/garden-skills/adapter.py build --workdir <wd>     # 缺工程时用 motion-showreel scaffold 初始化
python engines/garden-skills/adapter.py preview --workdir <wd>   # render.mjs --still 抽帧到 qa/stills
python engines/garden-skills/adapter.py render --workdir <wd>    # render.mjs 出 package/out/main.mp4
```

默认引擎（`engines/registry.json` 的 `default`）。工程目录 `<wd>/package/garden/`：设计阶段按 `motion-showreel` 的 `render(t)` 契约写 `index.html` + `motion.js` + `timeline.js`，适配器负责初始化、抽帧预览与渲染；有配音时自动带入 `audio/voice.wav`。

其余工具（`sound-studio`、`gpt-image-2`、`figure-studio` 等）按上游 `SKILL.md` 执行，入口在 `engines/garden-skills/upstream/skills/<tool>/SKILL.md`。

## 选用规则

- 动效宣传片/片头 → `motion-showreel`（通过本工具集调用）。
- 需要 BGM/SFX/混音/母带 → `sound-studio`。
- 需要图解素材 → `figure-studio`；云端生图 → `gpt-image-2`（本地生图优先用 `scripts/image/gen.py`）。
- 图文交付 → 内置 `skills/beautiful-article/`。
