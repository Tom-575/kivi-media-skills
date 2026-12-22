# 引擎：remotion-sticker（内置，可选引擎）

贴纸 MG 风格的口播包装引擎，基于 oldx-oneshot 的 Remotion 模板扩展，支持人物层（全屏 / 右下 PIP）、字幕胶囊、分段时间轴、贴纸卡、Q 版互动、模拟界面、BGM 与音效。

- **类型**：render（内置）
- **需要人物层**：是
- **上游**：`engines/remotion-sticker/upstream/assets/remotion-template`（`python scripts/setup_env.py --install` 默认下载）
- **提供**：`render.remotion`、`packaging.sticker-mg`、`presenter-layer`、`captions`、`timeline`、`sfx`
- **支持场景类型**：title、triCards、bigNumber、comparison、checklist、mockTyping、stickerBubble、timeline、diagram、presenter、bulletList、image、quote、cta、custom
- **依赖**：Node.js、ffmpeg、Remotion 运行时（共用）

## 适配器

```bash
python engines/remotion-sticker/adapter.py check  --workdir <wd>
python engines/remotion-sticker/adapter.py plan   --workdir <wd>
python engines/remotion-sticker/adapter.py build  --workdir <wd>
python engines/remotion-sticker/adapter.py preview --workdir <wd>
python engines/remotion-sticker/adapter.py render --workdir <wd>
python engines/remotion-sticker/adapter.py qc     --workdir <wd>
```

## 包装约定

- 视觉系统来自品牌包 `theme.json` 与 `design/STYLE.md`；每条片子的分章画面重新设计。
- 人物站位：开场/收尾全屏，中段右下 PIP；切换用横条 Wipe。
- 字幕：底部居中胶囊，关键词用主题强调色高亮。
- 组件库可复用 `doudou-whiteboard` 的手绘组件做白板段落。
- 技术约束：页面是时间的纯函数；动画用 `T("口播原话")` 绑定逐词时间；渲染前跑类型检查与 hooks 检查。
