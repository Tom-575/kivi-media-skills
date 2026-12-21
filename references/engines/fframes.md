# 引擎：fframes（Rust 渲染）

基于 Rust 的代码视频框架：每一帧是 Rust 返回的 SVG 树，编译成原生程序后用 ffmpeg 编码，渲染速度远快于逐帧截图方案，适合长片、数据密集动画。

- **类型**：render
- **需要人物层**：否（可叠视频层）
- **上游**：`engines/fframes/upstream`（`python scripts/engines.py install fframes` 下载；crate 在 `upstream/fframes`）
- **提供**：`render.rust`、`preview.editor`、`svg.scenes`
- **支持场景类型**：title、bigNumber、comparison、bulletList、diagram、timeline、image、quote、cta、custom
- **依赖**：Rust 工具链（`cargo`）；非 Windows 由 fframes-media 链接 ffmpeg
- **引擎说明**：`engines/fframes/SKILL.md`
- **官方 skill**：`engines/fframes/upstream/skills/fframes-video/SKILL.md`（+ `references/` 五篇；上游 `npx skills add https://fframes.studio` 的源）
- **工程模板**：`engines/fframes/template/`

## 适配器

```bash
python engines/fframes/adapter.py check   --workdir <wd>
python engines/fframes/adapter.py plan    --workdir <wd>
python engines/fframes/adapter.py build   --workdir <wd>   # 脚手架 package/fframes + 素材 + storyboard 副本
python engines/fframes/adapter.py preview --workdir <wd>   # cargo run --release -- frame 1s,50%,end
python engines/fframes/adapter.py render  --workdir <wd>   # cargo run --release -- render → package/out/main.mp4
python engines/fframes/adapter.py qc      --workdir <wd>
```

## 工程结构

`build` 会在 `package/fframes/` 生成：

```
Cargo.toml           # fframes 路径依赖（自动指向本机上游）+ release 增量编译配置
build.rs             # 监听 media/ 变化
src/lib.rs           # 视频定义（起步场景，按 storyboard 改写）
src/main.rs          # fframes::cli 入口
media/               # 字体、口播图、Logo、配音、人物视频、BGM
data/storyboard.json # 引擎无关分镜副本
```

## 接入要点

- `build` 只在目标文件不存在时写入模板，不覆盖已经写好的 `src/lib.rs`。
- 写场景时对照 `data/storyboard.json`：每场一个 `Scene` 或一个时间区间，`atKey` 用逐词时间换算成秒；文字宽度用 `frame.text_width` 量；字体放 `media/` 并按 family 名引用。
- 音频：`AudioMap::from([AudioTrack::new("voice.wav", Second(0.)..Eof)])`；字幕可开 `captions` 特性用 VTT。
- 人物层：把 `avatar/final_avatar.mp4` 放 `media/` 作为视频层叠加，或渲染后用 ffmpeg 合成。
- 渲染快，适合需要反复迭代或超长的片子；贴纸 Q 版与人物口播包装优先用 `remotion-sticker`，白板逐笔讲解优先 `whiteboard-teacher`。
- 本机没有 `cargo` 时 `engines.py list` 显示 MISS，装 Rust 工具链（rustup）即可。
