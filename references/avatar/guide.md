# 阶段 3：数字人视频

让口播图跟着配音开口说话并带自然手势。引擎不需要人物层时整段跳过。

## 输入与产物

- 输入：`out/merged.wav`、`out/words.json`、品牌包 `presenter.png` / `avatar/image.png` / `avatar_prompt.txt`
- 产物：`avatar/final_avatar.mp4`、`avatar/voice_final.wav`、`avatar/words_final.json`、`avatar/anomalies.json`

## 后端

| 后端 | 说明 | 默认 |
|---|---|---|
| `longcat` | 本地 LongCat-Video-Avatar 1.6（ComfyUI，w6a8，832×480，固定种子策略） | ✅ |
| `runninghub` | 云端 Omni 工作流（要密钥，按秒计费） | 可选 |
| `none` | 不生成人物层（纯白板/动效包装或用户自备真人视频） | 按引擎 |

后端实现放在 `scripts/avatar/`，入口 `scripts/avatar/run.py`。

## 步骤

1. **检查**：配音与逐词时间存在且指纹一致；口播图存在。
2. **处理图片**：按画幅等比中心裁剪，不拉伸不美化；检查裁头/裁手/偏糊/过暗等风险。
3. **分段**：每段 ≤14 秒，在停顿处切；切点优先句末 → 逗号 → 无标点，尽量均分。
4. **写动作提示词**：看图判类型 → 按场景定幅度 → 连续动作叙述 → 回到原姿态。不写嘴和表情，不用比喻；幅度按用户选的小/中/大。
5. **预览与样段**：报段数与预计耗时/费用；段数 > 10 先跑 1–2 段样段给用户看幅度。
6. **全量生成**：逐段落盘、断点续跑；旧片段收进 `takes/`，不丢。
7. **质检**：逐段 OCR 查幻觉文字/字幕痕迹，抽帧看口型、手势、身份稳定性；失败段换种子重生成（每段最多 2 次），无法消除的记入 `anomalies.json` 交给包装遮盖。
8. **拼接**：按音频裁多余帧，重建对齐后的 `voice_final.wav` 与 `words_final.json`。

## 规矩

- 不改图片内容，只等比裁剪；图里没有的商品/道具不写进动作。
- 先遮盖，再重跑；旧片段保留可换回。
- 提交生成前必须拿到用户对配音和段数/费用的确认，原话写入审批记录。

## 完成标准

`final_avatar.mp4`、`voice_final.wav`、`words_final.json` 齐全，时长与配音对齐，`anomalies.json` 已生成。下游用 `avatar/` 下的对齐产物，不用 `out/words.json`。
