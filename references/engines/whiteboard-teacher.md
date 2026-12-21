# 引擎：whiteboard-teacher（白板讲解）

把讲解稿变成代码逐笔绘制的白板讲解视频。整片是时间的纯函数，支持分段缓存、并行渲染、任意时刻预览。

- **类型**：render
- **需要人物层**：否
- **上游**：`engines/whiteboard-teacher/upstream`（`python scripts/engines.py install whiteboard-teacher`）
- **提供**：`explainer.whiteboard`、`render.chrome`、`style.whiteboard`（白板/黑板/书卷/暖色插画/科技深色）
- **支持场景类型**：title、bulletList、diagram、whiteboardDraw、bigNumber、comparison、checklist、image、quote、cta、custom
- **依赖**：Node ≥22、Chrome/Edge、ffmpeg、Python

## 适配器

```bash
python engines/whiteboard-teacher/adapter.py check  --workdir <wd>
python engines/whiteboard-teacher/adapter.py plan   --workdir <wd>
python engines/whiteboard-teacher/adapter.py build  --workdir <wd>
python engines/whiteboard-teacher/adapter.py preview --workdir <wd>
python engines/whiteboard-teacher/adapter.py render --workdir <wd>
python engines/whiteboard-teacher/adapter.py qc     --workdir <wd>
```

## 接入要点

- 上游有自己的分镜方法（`references/storyboard-method.md`）：一页一观点、`beats` 里 `object` 用具体物、`action` 用真动作、上屏文字 ≤8 字。
- `build` 时把 `design/storyboard.json` 翻成上游的 `storyboard.json`（`pages[]` + `beats[]`），再写 `script.js` 与 `pages/pNN.js`。
- 配音与逐词时间用本流程的 `voice_final.wav` / `words_final.json`（或 `out/`），跳过上游自带 TTS。
- 确定性红线：页面代码禁用 `Math.random()` / `Date.now()` / CSS transition / rAF；随机走 `PV.rng(seed)`。
- 分镜闸门：上游要求分镜写完先念给用户确认。
- 可选扩展：`whiteboard-teacher-motion` 增加原生 SVG 逐笔生长与 GIF 微动效素材。
