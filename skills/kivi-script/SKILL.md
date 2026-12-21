---
name: kivi-script
description: 内容层写稿导航——把主题、链接或零散素材变成可直接配音的口播稿（brief → outline → copy → 审稿 → 锁定）。用户要写口播稿、视频文案、分镜脚本、改稿或审稿，或做视频时缺文案时使用。
---

# Kivi Script：内容层写稿

把“要讲什么”变成一份能直接进配音的口播稿。只做内容，不碰配音、画面和渲染。

## 流程（四步一闸门）

1. **brief**：确认受众、平台、目标时长、语气、核心观点、CTA。参考链接和素材先核实，事实列清单；查不到的标“待核实”，不编。
2. **outline**：按 `references/guide.md` 写钩子 → 章节 → 每章一个论点 + 视觉隐喻建议 + 预计字数（按 4.5–5 字/秒反推）。
3. **copy**：写 `copy.txt`（口语化、短句、带标点、按段换行）和 `script.json`（`chapters` / `sentences` / `keywords` / `readHints`）。
4. **review**：按 `references/checklist.md` 自检，跑 `python scripts/script/check_copy.py --workdir <wd>`；然后**停下来把文案和时长估算交给用户审稿**。用户确认后写 `copy.sha256` 锁定，下游不改字。

**完成标准**：`copy.txt`、`script.json`、`copy.sha256` 三件齐全，且用户明确确认过文案。

## 导航

- 写法、结构、事实处理 → `references/guide.md`
- 自检清单 → `references/checklist.md`
- 各题材结构模板 → `references/templates.md`
- 写进项目目录、锁定与下游交接 → `references/guide.md` 末节
## 时长与字数预算（硬规则）

- 写稿前先按 `meta.duration_target` 定字数预算：中文口播按约 5.5–6.2 字/秒（含停顿，品牌音色以实测为准），30s 约 165–185 字，90s 约 500–550 字。
- `check_copy.py --target-seconds <目标>` 预计超时 >8% 直接阻断，必须先压稿再进配音；`voice` 阶段会再用实际音频时长复核 ±8%。
