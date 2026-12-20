# 工具：素材引擎（gpt-image-2 / figure-studio）

## gpt-image-2

- **类型**：asset
- **上游**：`repos/garden-skills/skills/gpt-image-2`
- **用途**：生成口播图、Q 版贴纸、封面、插画等静态图；本地 ComfyUI 为默认图像后端，本引擎作为可选替代。
- **注意**：先生成候选给用户挑；生成结果只是 PNG，不是视频。

## figure-studio

- **类型**：asset
- **上游**：`repos/garden-skills/skills/figure-studio`
- **用途**：用结构文件生成架构图、流程图、时序图、时间线等 SVG/PPTX/HTML，喂给包装引擎当图解素材。
- **注意**：只写结构（节点、连线、分组），坐标配色交给引擎；输出 SVG 可直接进 Remotion / 白板 / showreel。

## 适配器

```bash
python engines/gpt-image-2/adapter.py check --workdir <wd>
python engines/figure-studio/adapter.py check --workdir <wd>
```

实际生成按上游 `SKILL.md` 执行。
