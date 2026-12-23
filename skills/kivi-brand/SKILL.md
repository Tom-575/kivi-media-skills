---
name: kivi-brand
description: 资产层品牌包导航——建立、校验、冻结和复用系列品牌包（人设口播图、Q 版贴纸、音色、配色字体、BGM/音效、Logo/水印）。用户要建系列人设资产、整理口播图或贴纸或音色，或做视频缺品牌素材时使用。
---

# Kivi Brand：资产层品牌包

把一条系列反复用到的素材收进一个目录，校验后冻结。之后每条视频只读品牌包，不临时改资产。

## 品牌包目录

```
brand/<系列>/
  brand.json          # id、name、hash、版本、defaults
  characters/
    index.json        # {"default": "<角色id>", "items": {"<id>": {"name": ...}}}
    <角色id>/         # 如 female(女KIVI 默认) / male(男KIVI)
      presenter.png   # 口播图
      avatar/image.png # 按引擎画幅裁切版
      voice.json      # 音色来源：参考音频或描述词、种子
      avatar_prompt.txt
      assets/voice/ref.wav
  chibi/
    index.json        # {"default": "<变体id>", "items": {"<id>": {"name": ...}}}
    <变体id>/*.png    # Q 版透明贴纸，如 kiviq(KIVIQ版 默认)
  logo_on_light.png / logo_on_dark.png
  theme.json          # 配色、字体、卡片、站位、安全区
  bgm.wav  sfx/       # 固定音频资产
  style.md            # 视觉规范说明
```

旧布局（顶层 `presenter.png` / `avatar/` / `voice.json` / `chibi/*.png`）仍兼容，但新包按角色/Q 版变体分目录。项目 `meta.json` 用 `"character": "<角色id>"`、`"chibi": "<变体id>"` 覆盖默认项；不写即取各自 `index.json` 的 `default`。

## 流程

1. **盘点**：对照 `references/spec.md` 查已有资产，列出缺口。
2. **一次问齐**：口播图、Q 版、音色（10–20 秒干净人声或音色描述）、Logo/水印、BGM。可代做的（裁切、去底、切透明 PNG、合成 BGM）直接做，见 `references/authoring.md`。
3. **初始化**：`python scripts/brand/check_brand.py --init --brand <目录> --name "<系列名>"`。
4. **校验与冻结**：补齐后跑 `python scripts/brand/check_brand.py --brand <目录> --freeze`，把 hash 写进 `brand.json`。
5. **交给下游**：在项目 `meta.json` 的 `brand` 填品牌包路径或名字；多角色/多变体包按需填 `character` / `chibi`。

**完成标准**：`check_brand.py` 无缺失项，`brand.json` 已冻结 hash。

## 导航

- 每类资产的规格与验收 → `references/spec.md`
- 收集、整理、生成方法 → `references/authoring.md`
- 模板 → `packs/brand-template/`
