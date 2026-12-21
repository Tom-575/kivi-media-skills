# 引擎：web-video-presentation（网页演示交付）

自包含 HTML 演示页引擎：把分镜生成单文件 HTML（时间驱动的场景渲染），用 edge-tts 合成口播，再用 Chromium（CDP 截图）逐帧录制并合成为 MP4。

- **类型**：delivery（可选交付形态，非默认 MP4 引擎）
- **内置**：是（适配器自包含，无需上游仓库）
- **提供**：`delivery.web-deck`、`render.html-deck`、`audio.tts`
- **适合**：演示、talk demo、需要交互翻页的录屏内容；也用于风格模板对照（同一引擎、不同模板渲染不同版式）
- **依赖**：edge-tts、ffmpeg、Chromium（可用 `KIVI_CHROME` 指定路径）
- **安装**：`python scripts/setup_env.py --install` 会装好 edge-tts / ffmpeg；`python scripts/engines.py install web-video-presentation` 检查并标记为已装（内置无需下载）

## 适配器

```bash
python engines/web-video-presentation/adapter.py check   --workdir <wd>
python engines/web-video-presentation/adapter.py plan    --workdir <wd>
python engines/web-video-presentation/adapter.py build   --workdir <wd>   # 生成 package/index.html + audio.wav + timings.json
python engines/web-video-presentation/adapter.py preview --workdir <wd>   # 出 3 张静帧到 design/stills/
python engines/web-video-presentation/adapter.py render  --workdir <wd>   # 录制并合成 package/out/main.mp4
```

## 渲染约定

- 场景按分镜顺序排时间轴；每场口播用 `content.narration` 合成语音，`content.caption` 作为画面字幕。
- 画幅取分镜 `meta.aspect`（16:9 → 1280×720，9:16 → 720×1280）。
- 版式取 `design/style-template.json` 的 `template_id` / `template_version`：`chanpinjun` 走全屏素材快讯版式，`ai-fengxiangbiao` 走窗口卡片版式；`v0` / `v1` 按各自模板差异渲染。
- 品牌资产取 `design/style-template.json` 的 `brand`：logo 进片头/窗口栏，水印常驻，片尾落版。
