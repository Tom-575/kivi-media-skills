# 引擎：web-video-presentation（网页演示交付）

garden-skills 的点击驱动 16:9 网页演示：把文章或口播稿做成可录屏的“伪装成视频的网页”，可选合成口播音频。

- **类型**：delivery（可选交付形态，非默认 MP4 引擎）
- **上游**：`repos/garden-skills/skills/web-video-presentation`
- **提供**：`delivery.web-deck`
- **适合**：演示、talk demo、需要交互翻页的录屏内容。

## 适配器

```bash
python engines/web-video-presentation/adapter.py check --workdir <wd>
```

实际制作按上游 `SKILL.md` 执行；与主流程共用 `copy.txt` 与品牌包 `theme.json`。
