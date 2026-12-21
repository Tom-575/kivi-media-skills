# 工具：素材引擎（gpt-image-2 / figure-studio）

## 本地生图 CLI（默认空配置）

图像后端默认留空，自己配置后可用；本地 ComfyUI 桥接服务（如 `local_models/comfyui-image`，端口 8191）：

```bash
python scripts/config.py set image.backend comfyui
python scripts/config.py set image.comfyui.base_url http://127.0.0.1:8191
python scripts/image/gen.py check
python scripts/image/gen.py --prompt "一位白衣剑仙立于云海之巅" --out out.png --model zimage
```

模型可选 `zimage` / `klein` / `klein_amp`（以服务端 `/v1/models` 为准）。

## gpt-image-2

- **类型**：asset
- **上游**：`engines/garden-skills/upstream/skills/gpt-image-2`（随 `garden-skills` 工具集一起安装）
- **用途**：生成口播图、Q 版贴纸、封面、插画等静态图；本地 ComfyUI 为默认图像后端，本引擎作为可选替代。
- **注意**：先生成候选给用户挑；生成结果只是 PNG，不是视频。

## figure-studio

- **类型**：asset
- **上游**：`engines/garden-skills/upstream/skills/figure-studio`（随 `garden-skills` 工具集一起安装）
- **用途**：用结构文件生成架构图、流程图、时序图、时间线等 SVG/PPTX/HTML，喂给包装引擎当图解素材。
- **注意**：只写结构（节点、连线、分组），坐标配色交给引擎；输出 SVG 可直接进 Remotion / 白板 / showreel。

## 适配器

```bash
python engines/garden-skills/adapter.py check
python engines/garden-skills/adapter.py tools
```

实际生成按上游 `SKILL.md` 执行。
