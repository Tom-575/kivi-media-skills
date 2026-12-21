---
name: kivi-engine-fframes
description: kivi-media 的 fframes 渲染引擎——用 Rust + SVG 树逐帧生成视频，渲染速度最快。用户要做长片、数据密集动画、图形/文字动效、追求渲染速度，或点名 fframes 时使用。
---

# 引擎：fframes（Rust SVG 渲染）

fframes 是代码视频框架：每一帧是 Rust 函数返回的 SVG 树，编译成原生程序后用 ffmpeg 编码。渲染速度远快于逐帧截图方案，适合长片、数据密集动画与需要反复迭代的片子。

## 定位

- **类型**：render 引擎（不需要人物层，可叠加人物视频层）
- **官方 skill**：`engines/fframes/upstream/skills/fframes-video/SKILL.md`（fframes 仓库自带，含 api/design/audio/captions/3d 参考；`npx skills add https://fframes.studio` 装的就是它）
- **上游**：`engines/fframes/upstream`（`python scripts/engines.py install fframes` 下载；crate 在 `upstream/fframes`，也可用 `KIVI_ENGINE_FFRAMES` 指定）
- **适配器**：`engines/fframes/adapter.py`
- **模板**：`engines/fframes/template/`（由 `cargo fframes new` 的 standalone 模板裁剪而来）
- **依赖**：Rust 工具链（`cargo`）、ffmpeg（非 Windows 由 fframes-media 链接）

## 与主流程的契约

| 方向 | 文件 |
|---|---|
| 输入 | `design/storyboard.json`、`copy.txt`、`avatar/words_final.json` 或 `out/words.json`、`avatar/voice_final.wav` 或 `out/merged.wav`、品牌包素材 |
| 工程 | `package/fframes/`（`Cargo.toml`、`build.rs`、`src/lib.rs`、`src/main.rs`、`media/`、`data/storyboard.json`） |
| 输出 | `package/out/main.mp4` |

## 适配器命令

```bash
python engines/fframes/adapter.py check   --workdir <wd>
python engines/fframes/adapter.py plan    --workdir <wd>
python engines/fframes/adapter.py build   --workdir <wd>   # 脚手架工程 + 放素材 + 放 storyboard
python engines/fframes/adapter.py preview --workdir <wd>   # 抽帧（cargo run --release -- frame 1s,50%,end）
python engines/fframes/adapter.py render  --workdir <wd>   # 渲染并复制到 package/out/main.mp4
python engines/fframes/adapter.py qc      --workdir <wd>
```

## 动效原语与素材

- 引擎能力表：`engines/fframes/capabilities.json`。`validate_storyboard` 会拦下 fframes 不支持的 primitive（如 `sticker-pop`，fallback 为预渲染透明片段或 remotion-sticker）。
- 模板自带 `src/motion.rs`（`build` 会复制到工程）：纯函数实现 `packs/motion-kit.json` 的约定，配合 `frame.animate(&fframes::timeline!(at t0 => t1, animate 0.0_f32 => 1.0, Easing::Linear))` 取 0..1 进度后调用，如 `motion::kenburns(1.0, 1.12, p)`、`motion::slam(1.25, p)`、`motion::slide_in(60.0, p)`、`motion::count_up(0.0, 100.0, p)`。
- `build` 会把 `storyboard.json` 里 `media[].path` 指向的素材复制到 `media/`；写场景时用 `include_media_dir!` 引用，全屏素材作底、文字图形叠加其上。
- 素材运动参考：静图 `kenburns`/`pan`/`punch-in`（SVG transform 或 `<image>` 的 x/y/width/height）；视频用 `get_synced_video_frame`/`Clip` 播放并按需叠加；禁止常驻扫描条/漂移网格等装饰动画。

## 工程结构

```
package/fframes/
├── Cargo.toml          # fframes 路径依赖、release 增量编译配置
├── build.rs            # 监听 media/ 变化
├── src/
│   ├── lib.rs          # 视频定义：Video impl、场景、render_frame
│   └── main.rs         # 命令行入口（fframes::cli）
├── media/              # 字体、图片、音频（include_media_dir! 嵌入二进制）
└── data/storyboard.json  # 引擎无关分镜副本，供写场景时对照
```

## 写画面

`src/lib.rs` 用 `fframes::svgr!` 写 SVG，用 `frame.animate(fframes::timeline!(...))` 做动画，时间绑定用 `at` / `on` 配合分镜里的 `atKey` 换算出的秒数（来自逐词时间）。

- 多场景：实现 `Scene` trait，`Video::duration()` 返回 `Duration::Auto`。
- 文字宽度：`frame.text_width(ctx, FontQuery{..}, text)` 量字，避免溢出。
- 字体：放进 `media/`，`include_media_dir!` 后按 family 名使用。
- 音频：`AudioMap::from([AudioTrack::new("voice.wav", Second(0.)..Eof)])`；字幕可开 `captions` feature 用 VTT。
- 渲染前先 `inspect` 查缺字体、文字裁切、逐帧 panic。

## 常用命令

```bash
cd package/fframes
cargo run --release -- timeline            # 场景、时长、音轨
cargo run --release -- frame 1s,50%,end    # 抽帧到 frames/
cargo run --release -- strip 0..2s -n 8    # 拼图到 strip.png
cargo run --release -- inspect             # 检查缺资源/裁切/panic
cargo run --release -- render --draft      # 半分辨率快速样片
cargo run --release -- render              # 全量渲染 → out.mp4
```

所有子命令加 `--json` 可取机读结果。

## 限制与注意

- 本机没有 `cargo` 时引擎状态为 MISS：先装 Rust 工具链（rustup），适配器会明确报缺。
- Windows 上 fframes 链接预编译 FFmpeg；非 Windows 走 `h264` / `libav-agree-gpl` 特性。
- 画面语言偏图形/数据/文字动效；贴纸 Q 版与人物口播包装优先用 `remotion-sticker`，白板逐笔讲解优先 `whiteboard-teacher`。
- 人物层：把 `avatar/final_avatar.mp4` 放进 `media/` 作为视频层叠加，或在 `render` 后用 ffmpeg 合成。
- 需要较新 Rust（edition 2024）与 release 编译；首次编译较慢，之后增量很快。
