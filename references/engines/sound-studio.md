# 工具：sound-studio（音频引擎）

garden-skills 的音频工具：离线合成音效/提示音/短配乐/环境声，搜索免费音效并记录授权，按 JSON 混音与闪避，按平台规格做响度母带与验收回执。

- **类型**：audio（跨引擎工具，不单独出片）
- **上游**：`engines/garden-skills/upstream/skills/sound-studio`（随 `garden-skills` 工具集一起安装）
- **提供**：`audio.sfx`、`audio.mix`、`audio.master`

## 用在哪

- 品牌包 `sfx/`、`bgm.wav` 的生成与整理。
- 成片混音：人声 + BGM 闪避 + 音效，输出符合平台响度规格的音轨。
- 交付前测量：响度（LUFS）、真峰值、循环接缝。

## 适配器

```bash
python engines/garden-skills/adapter.py check
python engines/garden-skills/adapter.py tools
```

实际制作按上游 `engines/garden-skills/upstream/skills/sound-studio/SKILL.md` 执行。
