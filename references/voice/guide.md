# 阶段 2：配音与逐词时间

把锁定后的文案合成配音，并得到逐词时间与停顿，交给人物层和设计层。

## 输入与产物

- 输入：`copy.txt`（已锁定）、品牌包 `voice.json`（音色来源、后端、种子）
- 产物：`out/merged.wav`、`out/words.json`、`out/timeline.json`

## 后端

| 后端 | 说明 | 默认 |
|---|---|---|
| `edge` | 免费线上 edge-tts，自带词级时间，无需密钥 | ✅ 默认 |
| `qwen3tts` | 本地 Qwen3-TTS（Base 克隆 / CustomVoice / VoiceDesign），路径读 `config tts.qwen3tts.*` | 配置后可用 |
| `bailian` | 云端百炼声音复刻 + TTS（要密钥，按量计费） | 仅用户明确选择 |

后端选择顺序：`--backend` → 项目 `meta.voice_backend` → 品牌包 `voice.json.backend` → `config tts.backend` → `edge`。

项目未指定品牌包时，`config brand.default` 作为默认品牌（新项目 `init` 自动写入 `meta.brand`，音色与视觉资产一起默认生效）。

本地 Qwen3-TTS 配置示例：

```bash
python scripts/config.py set tts.backend qwen3tts
python scripts/config.py set tts.qwen3tts.python E:/path/to/qwen3tts/venv/Scripts/python.exe
python scripts/config.py set tts.qwen3tts.models_dir E:/path/to/qwen3tts/pretrained_models
python scripts/config.py set tts.qwen3tts.model Base   # Base | CustomVoice | VoiceDesign
```

`qwen3tts` 克隆模式需要品牌包 `voice.json` 的 `ref` 指向参考音频；逐词时间按句时长估算（没有本地 ASR 时）。后端实现放在 `scripts/voice/`，由 `scripts/voice/run.py` 统一入口接入 `pipeline.py voice`。

## 步骤

1. **检查前置**：`copy.sha256` 存在且匹配；品牌包 `voice.json` 可用；后端与依赖就绪。
2. **拆句**：按标点拆成句，不改字、不合并原意；长句按整句处拆，控制在单句可读范围。
3. **合成**：逐句生成，按“文本 + 音色 + 指令”缓存；失败或空音频自动重试。
4. **对齐**：edge 用词边界时间戳；本地后端没有 ASR 时按句时长估算词级时间，生成 `out/words.json`（`words` / `pauses` / `segments` / `total_seconds`）。
5. **核对**：逐句文本与原文比对，报出低置信度/错读；全部通过后记录音频指纹。

## 规矩

- **音频只由本阶段生成**：不调速、不手工剪辑；要改就重新合成，并让下游重做。
- **不改文案**：念的就是 `copy.txt` 原文；发现可疑处在交付时提。
- 合成与对齐记音频指纹，下游脚本核对指纹，不一致就停下。
- 花钱/耗时的操作默认预览，加 `--yes` 执行。

## 完成标准

`out/merged.wav` 与 `out/words.json` 存在、时长一致、逐句核对通过。之后：
- 用户开头选了“要听”→ 停下给试听；否则继续 avatar（若引擎需要人物层）或 design。
