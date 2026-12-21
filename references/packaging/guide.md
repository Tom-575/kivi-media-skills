# 阶段 5–6：包装、渲染与质检

把分镜交给选定的引擎翻译成工程并渲染成片。引擎无关的规矩在这里，引擎自己的用法读 `references/engines/<id>.md`。

## 引擎无关的包装规矩

- **常驻框架**：底部字幕胶囊 + 分段时间轴是强制框架；底部 15–20% 留白，人物卡和道具不伸入字幕带。
- **字幕**：按 `words_final.json` 或原文生成，一句一条；关键词高亮；字幕与文案逐字一致。
- **人物站位**：没说时默认右侧、缩小时右下角；参考片或用户另有要求照它（用命名站位）。
- **关键信息大字**：价格、数量、型号、专有名词、结论压满画面，不只放小卡片里。
- **满屏动画要演完**：人物被满屏动画盖住时，动画演完并停留 ≥1 秒才换场；没有停顿就插空档。
- **模拟界面照真实产品**：先要真实截图；不编产品没有的控件；左上角标“界面演示”。
- **录屏先过隐私**：密钥、账号、余额、对话先模糊，原始录屏不进工程和交付目录。
- **不改原声**：只加音效/BGM；人声内容与音量不变；BGM 压低不抢人声。

## 适配器命令

```bash
python engines/<id>/adapter.py check   --workdir <wd>
python engines/<id>/adapter.py plan    --workdir <wd>     # 校验 storyboard 与引擎能力
python engines/<id>/adapter.py build   --workdir <wd>     # 翻译成引擎工程
python engines/<id>/adapter.py preview --workdir <wd>     # 静帧/样段，闸门用
python engines/<id>/adapter.py render  --workdir <wd>     # 全量渲染
python engines/<id>/adapter.py qc      --workdir <wd>     # 引擎侧质检
```

`pipeline.py pack --workdir <wd> --engine <id>` 会做 check + plan 并给出下一步。

## 质检

- **通用**：时长与音画对齐、黑帧/卡顿/静音扫描、字幕与文案一致、关键点抽帧审片、无越界/遮挡/异常空白。
- **成片对照验收（必跑）**：
  ```bash
  python scripts/design/compare_render.py --workdir <wd> --reference <参考片分析目录或 shots.json>
  ```
  检查画幅、静止段占比（>35% 失败、>20% 提醒）、暗/黑画面段、中位运动量不足参考 40% 失败、节奏偏慢提醒；报告写 `design/render_compare.json`。不通过先回 design 补 `media` 运动与 `beats`，再渲染。
- **引擎侧**：由适配器 `qc` 执行（如白板引擎的确定性校验、Remotion 的渲染前类型检查）。
- **人物侧**：`avatar/anomalies.json` 的异常时间段在包装中遮盖，不重复生成。

## 交付与清理

1. 成片复制到 `final/`，起看得懂的文件名；写 `PRODUCTION_LOG.md`（时间、成本、生成段数、token 用量）。
2. `python scripts/cleanup.py --workdir <wd> --yes` 只删可免费重生成的文件（质检图、静帧、样段、非成片渲染产物）。
3. 按 `references/pipeline.md` 的交付格式汇报。

## 完成标准

`final/` 有可播放成片，通用质检通过，`compare_render.py` 无 error，抽帧审片通过，`PRODUCTION_LOG.md` 已写，清理已执行。
