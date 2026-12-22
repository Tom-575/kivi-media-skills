# popost 引擎：HTML/CSS 场景复刻与渲染

## 何时用

- 参考片/模板是 **贴纸信息图、便签排版、方格纸科普、多图层文字动画、强排版标题** 等 HTML/CSS 友好风格（如林亦 LYi 类讲解视频）→ **优先 popost**，不要用 fframes 单底图 + SVG 文字硬撑。
- fframes 只适合简单 SVG 布局或需要 Rust 精确逐帧控制的场景。

## 工作流

1. 读 `repos/popost/skills/popost/SKILL.md` 与 `references/video.md`（工程结构、`video.json`、`scenes/*.html`、渲染命令）。
2. 在 workdir 建 `project/`：`video.json` + `scenes/*.html` + `assets/`（原始件：方格纸底、透明贴纸、截图、口播图、短剧）。
3. 每场 HTML 用真实排版合成：白纸便签、标签、便签条、大数字、贴纸 `<img>`、荧光笔/红笔 SVG，逐元素 CSS keyframes 做入场/回弹/扫过/绘制；不要烘焙整张信息图 PNG。
4. 渲染与校验：
   ```bash
   python engines/popost/adapter.py build --workdir <wd>
   python engines/popost/adapter.py preview --workdir <wd>
   python engines/popost/adapter.py render --workdir <wd>
   ```
   成片输出 `package/out/main.mp4`，再进 `pipeline.py qc`。

## 与 storyboard 的关系

- `design/storyboard.json` 仍用于时间轴、口播、素材 `kind` 与节拍规划；`project/scenes/*.html` 是最终画面实现。
- `media[]` 引用原始素材；贴纸、便签、标题、高亮在 HTML/CSS 中分层实现。
