# 范围、场景与引擎选择

## 先判范围

- 要一条完整视频 → 全流程。
- 只要某一段 → 只做那一段（写稿、配音、人物、包装、渲染）。
- 已有项目要改 → 先 `status.py`，按 `references/pipeline.md` 的重做矩阵决定从哪开始。

## 内容场景

场景决定配音语气、人物动作方向和包装密度：

| 场景 | 语气 | 画面特征 |
|---|---|---|
| 知识口播 / 教程 | 清晰、有节奏、口语化 | 大字要点、贴纸卡、分段时间轴 |
| 吐槽 / 人设 IP | 第一人称、自嘲、有情绪起伏 | Q 版互动、表情包、章节吐槽卡 |
| 产品介绍 / 带货 | 卖点前置、数字突出 | 大字价格/型号、对比卡、模拟界面 |
| 科普 / 图解 | 因果推进、逐笔展开 | 白板手绘、图示、箭头生长 |
| 宣传 / 片头 | 短促、有冲击力 | 高动效、排版动画、节奏卡点 |
| 故事 | 画面随情节推进 | 场景切换、连续叙事 |

看不出来且几种理解差别大时问一句；否则自己定，交付时说明。

## 素材采集

只有主题、日报链接或事件链接时，先走 `skills/kivi-material/SKILL.md`。发现层复用内置的 `skills/aihot/SKILL.md` 或外部搜索工具，采集层级联抓原文、官网、截图、图片和视频，归档到 `assets/research/<批次>/`。图文交付直接复用内置的 `skills/beautiful-article/SKILL.md`，不另建 skill。

## 风格模板

用户给参考视频、要“同款风格”或要从模板库选风格时，先走 `skills/kivi-video-style-reuse/SKILL.md`。模板按视频类型和作者两级存放，路径 `templates/<type-id>/<author-id>/v<N>.json`（默认取最新版本）。选定后 `apply` 写出 `design/style-template.json`，再由 `skills/kivi-design/SKILL.md` 照它写 STYLE.md 与分镜，品牌元素强制注入。

## 引擎分类

| 引擎 | 类型 | 需要人物层 | 适合 | 默认 |
|---|---|---|---|---|
| `garden-skills` | toolkit | 否 | 一个仓库装齐 garden 工具集：`motion-showreel`（动效短片，可作渲染引擎）、`sound-studio`（音频）、`gpt-image-2`（生图）、`figure-studio`（图解）等 | ✅ 默认引擎 |
| `remotion-sticker` | render | 是 | 口播、教程、吐槽、产品介绍，自由度最高 | 默认安装 |
| `doudou-whiteboard` | component | — | Remotion 手绘组件库，嵌入内置引擎或白板引擎 | — |
| `whiteboard-teacher` | render | 否 | 知识讲解、科普、图解、项目介绍 | — |
| `whiteboard-teacher-motion` | render | 否 | 白板 + 原生 SVG 逐笔生长与 GIF 微动效素材 | — |
| `popost` | render | 否 | HTML/CSS 场景复刻与强排版（便签/贴纸信息图/方格纸科普/大字标题）；CLI `describe` 也用于参考片本地拆解 | — |
| `fframes` | render | 否（可叠视频层） | 长片、数据密集动画、追求渲染速度、精确逐帧控制 | 已安装 |
| `web-video-presentation` | delivery | — | 网页演示交付（非默认 MP4） | 内置 |

## 选择规则

1. 用户点名引擎 → 用它（未安装则提示安装，不自动换）。
2. 用户点名风格 → 按上表匹配；例如“手绘白板讲解”选 `whiteboard-teacher`（要逐笔 SVG/GIF 微动效选 `whiteboard-teacher-motion`），“动效宣传片”选 `garden-skills` 里的 `motion-showreel`，实拍/截图/强排版编辑风格优先 `popost` + 真实采集素材，长片/数据密集选 `fframes`。
   注意区分 popost 两个身份：CLI `popost video describe` 用于参考片拆解分析；`popost` 引擎用于 HTML/CSS 成片渲染。
3. 内容不需要人物层（纯科普/图解/宣传）→ 优先不需要人物层的引擎，跳过 avatar。
4. 有数字人、要贴纸 MG 包装 → `remotion-sticker`。
5. 没有可用引擎 / 未指定引擎 → 默认 `garden-skills`（`motion-showreel` 代码动效，`registry.default`）；缺依赖时先 `python scripts/engines.py check garden-skills`，再回退 `remotion-sticker`。

## 安装与检查

引擎按需下载到本包 `engines/<id>/upstream/`，`engines/registry.json` 记录每个引擎的上游仓库、下载地址与适配器：

```bash
python scripts/engines.py list            # 看所有引擎与可用状态
python scripts/engines.py check <id>      # 看某个引擎缺什么
python scripts/engines.py install         # 装默认引擎（registry.default_install）
python scripts/engines.py install fframes web-video-presentation   # 装指定引擎
python scripts/engines.py install --source <本地仓库目录>           # 离线从本地目录装
```

解析顺序：环境变量 `KIVI_ENGINE_<ID>` → `engines/<id>/upstream/` → 本包同级目录（如 `repos/whiteboard-teacher-video`）。缺失时只降级，不阻塞已装引擎。

## 引擎能力与分镜

每个引擎支持的 `scene_types` 写在 `engines/registry.json`，适配器的 `plan` 会校验 `design/storyboard.json`。核心场景词表见 `packs/scene-types.json`；引擎可扩展 `custom` 或自己的 `native` 字段。
