# 阶段 3：数字人视频

让口播图跟着配音开口说话并带自然手势。引擎不需要人物层时整段跳过。

## 输入与产物

- 输入：`out/merged.wav`、`out/words.json`、品牌包 `presenter.png` / `avatar/image.png` / `avatar_prompt.txt`
- 产物：`avatar/final_avatar.mp4`、`avatar/voice_final.wav`、`avatar/words_final.json`、`avatar/anomalies.json`

## 后端

| 后端 | 说明 | 默认 |
|---|---|---|
| `longcat` | 本地 LongCat-Video-Avatar 1.6（ComfyUI HTTP，w6a8，默认 768×512，固定种子） | 配置后可用 |
| `runninghub` | 云端 Omni 工作流（要密钥，按秒计费） | 可选 |
| `none` | 不生成人物层（纯白板/动效包装或用户自备真人视频） | 按引擎 |

后端默认留空，必须自己配置。`longcat` 配置示例：

```bash
python scripts/config.py set avatar.backend longcat
python scripts/config.py set avatar.longcat.server http://127.0.0.1:8188
python scripts/config.py set avatar.longcat.comfy_dir E:/path/to/longcat-comfyui/ComfyUI
python scripts/config.py set avatar.longcat.model w6a8
```

后端实现放在 `scripts/avatar/`，入口 `scripts/avatar/run.py`。

## 步骤

1. **检查**：配音与逐词时间存在且指纹一致；口播图存在；后端已配置且服务可用。
2. **处理图片**：按画幅等比中心裁剪，不拉伸不美化；检查裁头/裁手/偏糊/过暗等风险。
3. **写动作提示词**：看图判类型 → 按场景定幅度 → 连续动作叙述 → 回到原姿态。不写嘴和表情，不用比喻；幅度按用户选的小/中/大。
4. **确认后生成**：整条一次生成（`longcat` 走 ComfyUI 队列，断点续跑，旧片段收进 `clips/`）；未加 `--yes` 只报计划。
5. **质检**：抽帧看口型、手势、身份稳定性；无法消除的异常记入 `anomalies.json` 交给包装遮盖。
6. **对齐**：重建对齐后的 `voice_final.wav` 与 `words_final.json`。

## 规矩

- 不改图片内容，只等比裁剪；图里没有的商品/道具不写进动作。
- 先遮盖，再重跑；旧片段保留可换回。
- 提交生成前必须拿到用户对配音和预计耗时/费用的确认，原话写入审批记录。
- **口型对齐硬规则**：`final_avatar.mp4` 时长必须与 `voice_final.wav` 一致（差 ≤0.5s）；禁止用 `-stream_loop` 把短数字人循环铺到别的口播上。数字人只有开头几秒时，只在对应时间段展示，其余段落用静态 `presenter.png`，且静图不做嘴型动画。`qc` 阶段 `scripts/design/avatar_gate.py` 会拦截时长不一致。

## 完成标准

`final_avatar.mp4`、`voice_final.wav`、`words_final.json` 齐全，时长与配音对齐，`anomalies.json` 已生成。下游用 `avatar/` 下的对齐产物，不用 `out/words.json`。
