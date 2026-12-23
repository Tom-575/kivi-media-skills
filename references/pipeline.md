# 项目目录与阶段交接

阶段之间不直接互相调用，只通过同一个项目目录（workdir）交接。前一阶段写产物，后一阶段读产物；任何一步断了都能接着做，也能从中间某阶段进来。

## 项目目录

默认根目录 `~/.kivi-media/`（环境变量 `KIVI_WORKSPACE` 可改）。`projects/<日期-标题或哈希>/` 下：

```
workdir/
├── meta.json                 标题、copy 哈希、品牌包引用、引擎、规格
├── state.json                各阶段状态、输入哈希、审批记录
├── copy.txt                  文案原文（审稿后一字不改）
├── script.json               章节、句子、强调关键词、数字专名读法
├── copy.sha256               文案锁定哈希
├── out/
│   ├── merged.wav            ★ 整条配音
│   ├── words.json            ★ 逐词时间与停顿
│   └── timeline.json         每段配音起止
├── avatar/
│   ├── image.png             处理过的口播图
│   ├── plan.json, prompts/   分段与提示词
│   ├── clips/                各段原始视频（含种子）
│   ├── final_avatar.mp4      ★ 人物视频
│   ├── voice_final.wav       与人物视频对齐的配音
│   ├── words_final.json      与人物视频对齐的逐词时间
│   ├── anomalies.json        需要包装遮盖的异常时间段
│   └── qc/                   抽帧与质检结果
├── design/
│   ├── STYLE.md              本片风格说明
│   ├── style-template.json   选用的风格模板与品牌套用清单（可选）
│   ├── storyboard.json       ★ 引擎无关分镜
│   └── stills/               风格静帧与样段
├── package/                  引擎工程（Remotion / 白板 / showreel / fframes …）
│   └── out/main.mp4          渲染成片
├── qc/                       质检图与报告
├── final/                    ★ 交付成片
├── assets/                   本片素材（从品牌包复制或新建）
│   └── research/<批次>/      素材层产物：manifest.json、每条目 meta.json、images/、videos/、screenshots/
└── PRODUCTION_LOG.md         时间、成本、生成段数
```

品牌包是系列级资产，放在 `~/.kivi-media/brands/<系列>/`（见 `skills/kivi-brand`），不随单个项目改动。

## 阶段交接物

| 从 | 到 | 文件 | 用途 |
|---|---|---|---|
| material | script/design/图文 | `assets/research/<批次>/manifest.json`、`notes.md` | 原文、官网、截图、图片、视频与来源链 |
| script | 全部下游 | `copy.txt`、`script.json`、`copy.sha256` | 口播原文、章节关键词；哈希锁定后不改字 |
| brand | voice/avatar/design/pack | `brand/<系列>/` | 人设图、音色、主题 token、BGM/音效 |
| voice | avatar/design | `out/merged.wav`、`out/words.json` | 驱动人物；分镜落点按词对齐 |
| avatar | design/pack | `avatar/final_avatar.mp4`、`voice_final.wav`、`words_final.json` | 人物层与对齐后的音频/逐词时间 |
| avatar | pack | `avatar/anomalies.json` | 异常时间段，包装时遮盖 |
| design | pack | `design/storyboard.json`、`design/STYLE.md`、`design/style-template.json` | 分镜、风格与品牌套用清单，引擎适配器的输入 |
| pack | qc | `package/out/main.mp4` | 待检成片 |
| qc | 交付 | `final/*.mp4`、`PRODUCTION_LOG.md` | 最终交付 |

## 状态与跳过

- `state.json` 记录每阶段 `status`、`input_hash`、`outputs`、`updated_at`；`status.py` 同时按产物文件判断，产物在就算完成。
- 输入变了（例如 copy 哈希变了）时，下游阶段自动视为过期。
- 审批记录在 `state.json.approvals`，保存用户原话与时间，供交付时引用。

## 改了什么，后面重做什么

| 改了什么 | 要重做什么 |
|---|---|
| 文案 | 全部（新项目） |
| 品牌包（音色/人设图/主题） | 音色变 → voice 起全部；人设图变 → avatar 起全部；仅主题 token 变 → design/pack |
| 配音 | avatar（口型时长都变）、design/pack |
| 口播图 | avatar 从处理图片开始；voice 不用动；pack 重渲 |
| 某几段数字人 | 只重跑那几段 → 拼接质检 → pack 重渲 |
| 风格/分镜 | 只重做 design/pack；换模板时先重新 `style.py apply` |
| 换引擎 | 只重做 pack（storyboard 仍可复用，按引擎 scene_types 调整） |

## pack 前自动准备

- **模板素材**：模板有 `asset_manifest` 且 `assets/generated/manifest.json` 不存在时，自动跑 `scripts/material/gen_assets.py --use-model`（本地生图不可用走程序化兜底）。
- **真实素材门禁**：模板 `asset_manifest` 含必填 `collected_*` 时，`design`/`pack` 先检查 `assets/research/*/manifest.json` 与对应截图/图片/视频是否归档，缺失直接失败并给出 `material.py collect` 命令；`gen_assets.py` 不会用生成图顶替 `collected_*`，并校验 `generation_policy.limits` 的生成占比上限（调试可用 `--skip-material` 显式跳过）。
- **garden 工程编译**：`garden-skills` 且缺 `package/garden/index.html` 时，自动跑 `scripts/design/compile_garden.py`，把 `storyboard.json` 编译成 `render(t)` 工程（已手写工程则跳过）。
- **变量注入**：对 `package/` 与 `project/` 自动跑 `scripts/design/inject_vars.py`，有未解析的 `{{...}}` 直接失败。
- **qc 保真门禁**：项目提供参考片（`meta.reference_video` 或 `wd/reference*.mp4`）时，`scripts/design/fidelity_gate.py` 用 popost 本地测量对比成片与参考片（节奏/镜头时长/运动量/色板），低于阈值（默认 0.55）失败；无参考片则跳过。

## 从中间进来

| 手里有什么 | 从哪开始 |
|---|---|
| 只有主题/素材 | script |
| 已有文案 | script（审稿锁定，生成 script.json） |
| 已有录音 | voice（只做对齐）或直接进 design |
| 已有口播视频 | pack（指定人物视频、原声、逐词时间） |
| 已有项目要换风格 | design/pack |

## 单入口命令

```bash
python scripts/pipeline.py init --title "标题" --copy copy.txt --brand kivi
python scripts/pipeline.py script --workdir <wd> --approve "用户确认原话"
python scripts/pipeline.py brand  --workdir <wd>
python scripts/pipeline.py design --workdir <wd>
python scripts/pipeline.py pack   --workdir <wd>                      # 默认引擎 garden-skills
python scripts/pipeline.py pack   --workdir <wd> --engine popost     # 指定引擎（popost / fframes / remotion-sticker 等）
python scripts/pipeline.py qc     --workdir <wd>
python scripts/pipeline.py batch  --manifest jobs.json               # 批量：对多个已备好分镜的项目依次 pack/render + qc
python scripts/pipeline.py all    --workdir <wd>
python scripts/status.py --workdir <wd>
```

阶段脚本失败时退出码非零，机读结果里有 `error` 和 `next`；加 `--json` 取最后一行 JSON。

## 交付汇报格式

1. **结论**：成片路径、时长、尺寸、花费（本地默认 0）。
2. **各阶段一两行**：文案字数/时长；配音句数与核对；人物视频段数与质检/遮盖；包装引擎与风格。
3. **检查结果**：黑帧、卡顿、静音、音画对齐、字幕与文案一致。
4. **请用户确认**：音色、语气、口型、手势、节奏、听感。
5. **清理**：腾出多少空间，哪些缓存可清。
