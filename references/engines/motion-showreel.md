# 引擎：motion-showreel（代码动效短片）

garden-skills 的代码动效引擎：页面暴露确定性的 `render(t)`，逐帧截图后 ffmpeg 合成；画面、口播、配乐、音效共用 `timeline.js`。支持 43 种风格与最长 20 分钟按章构建。

- **类型**：render
- **需要人物层**：否
- **上游**：`repos/garden-skills/skills/motion-showreel`
- **提供**：`motion.showreel`、`render.chrome`、`audio.timeline`、`style.library`
- **支持场景类型**：title、bigNumber、comparison、bulletList、diagram、image、quote、cta、timeline、custom
- **依赖**：Node、Chrome、ffmpeg

## 适配器

```bash
python engines/motion-showreel/adapter.py check  --workdir <wd>
python engines/motion-showreel/adapter.py plan   --workdir <wd>
python engines/motion-showreel/adapter.py build  --workdir <wd>
python engines/motion-showreel/adapter.py preview --workdir <wd>
python engines/motion-showreel/adapter.py render --workdir <wd>
python engines/motion-showreel/adapter.py qc     --workdir <wd>
```

## 接入要点

- 上游流程：需求确认 → brief → 风格帧确认 → 制作 → 预览确认 → 导出。
- 口播稿必须用用户原稿；可用本流程的配音，或上游 TTS/用户录音。
- 风格帧闸门与我们的 design 闸门对齐：先 3 个方向/静帧，再全量。
- 适合宣传片、产品片、片头、高动效讲解；不适合需要人物口播层的场景。
