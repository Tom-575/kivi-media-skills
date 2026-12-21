# 品牌包资产规格

品牌包是系列级资产，一次做好、每条视频复用。目录默认在 `~/.kivi-media/brands/<系列>/`。

## 必备

| 文件 | 规格 | 验收 |
|---|---|---|
| `brand.json` | `id`、`name`、`version`、`hash` | 可解析，id/name 非空 |
| `presenter.png` | 口播图，面部与双手清晰，嘴闭表情平静 | 存在，建议 ≥1280×720 |
| `avatar/image.png` | 按引擎画幅（默认 832×480）等比中心裁剪 | 存在，与 presenter 同源 |
| `theme.json` | 配色、字体、卡片、人物站位、安全区 | 可解析，含 `tokens` |
| `voice.json` | 后端、模式（clone/design）、参考音频或描述词、种子 | 可解析 |
| `style.md` | 视觉规范：定位、配色、版式、分章画面、声音 | 非空 |

## 推荐

| 文件 | 规格 |
|---|---|
| `chibi/*.png` | Q 版贴纸，透明底 PNG，多姿态（困、开心、敲键盘、点赞、惊讶、睡） |
| `logo_on_light.png` / `logo_on_dark.png` | 透明底 Logo，浅底/深底两版 |
| `bgm.wav` | 固定 BGM，循环或按时长延展 |
| `sfx/*.wav` | 弹入、转场、提示、按键等音效 |
| `avatar_prompt.txt` | 数字人动作提示词（按幅度分档） |

## theme.json 结构

```json
{
  "pack": "cream-mint",
  "tokens": {
    "bg": "#FDF8EC", "ink": "#12233F", "accent": "#3FB8A8",
    "accent2": "#F58A6E", "yellow": "#F6C453", "white": "#FFFFFF"
  },
  "fonts": {"title": "Noto Sans SC 900", "body": "Noto Sans SC 500"},
  "layout": {"safeBottom": 0.18, "pip": "right-bottom", "caption": "bottom-center"},
  "watermark": {"logo": "logo_on_light.png", "text": "Kivi"}
}
```

## voice.json 结构

```json
{
  "backend": "",
  "mode": "clone",
  "ref": "assets/voice/ref.wav",
  "seed": 29,
  "desc": ""
}
```

- `backend` 留空 = 跟随全局配置 `config tts.backend`（默认 `edge`，免费线上无需密钥）；品牌包要锁定后端时填 `edge` / `qwen3tts` / `bailian`。
- `ref` 是克隆模式的参考音频；`qwen3tts` 克隆模式必填。

## 验收与冻结

```bash
python scripts/brand/check_brand.py --brand <目录>
python scripts/brand/check_brand.py --brand <目录> --freeze
```

`--freeze` 把关键资产哈希写进 `brand.json.hash`；下游可据此判断品牌包是否变更。
