# 视频复现问题复盘记录

## 范围

- 参考片：抖音两条 AI 事件视频
- 风格模板：`weekly-ai-roundup/chanpinjun@v3`、`weekly-ai-roundup/ai-fengxiangbiao@v3`
- 品牌：`lazy_cat`（LazyCat，`lazycat-cream-mint`）
- 成片：
  - 2026-12-18 主题：2 模板 × 2 引擎（garden-skills / fframes）= 4 条 90s
  - 2026-12-19 主题：2 模板 × fframes = 2 条 30s
- 记录目的：把会话中用户发现的问题、直接原因、根因归属、处理结果和未关闭项固定下来，避免后续复现再踩。

## 一、问题总表

| 编号 | 阶段/对象 | 用户反馈或现象 | 直接原因 | 根因归属 | 处理 | 状态 |
|---|---|---|---|---|---|---|
| 1 | 12-18 四条成片 | 「为什么动画都没有？」 | 渲染实现只保留版式：横屏 `bignum/list/quote/cta` 无时间变量，竖屏只有绿色高亮条在动，fframes 只有图片 6%–8% 缓推和进度条 | 渲染实现为主；STYLE.md 太粗、模板缺可执行动画节拍、QA 运动警告不阻断 | 增加叙事动画与特效；补 motion_gate 与 storyboard 动画校验；重写 fframes 动画渲染 | 模板已修复；12-18 旧成片未重渲染，仍为旧版 |
| 2 | 12-18 模板 | v2 hook 直接引用原片标题/承诺，与 `do_not_copy` 冲突；`material_brief` 缺画幅与数量规格；音频缺 `p95/max` | 模板字段不完整、约束与示例冲突 | 模板编写 | v3 改为不引用原片原话，补素材规格与音频实测 | 已修复 |
| 3 | 12-19 素材 | 「图片、视频等素材太少了，看看是不是素材 skill 的问题」 | 采集只拿到少量图片/截图；未处理 `srcset` 最大图、懒加载图；截图可能白页；默认素材上限偏低；下载视频未抽帧给静态渲染器用 | 素材 skill 能力不足 + 来源页本身媒体少 | 优化 `scripts/material/material.py`：`srcset` 最大图、懒加载、`screenshot_min`、空白截图退条目页、视频抽帧入 `images/`、默认 `max_assets=12`、`max_videos=4` | 已优化；12-19 新采集仍有来源缺口（见第四节） |
| 4 | 两个 v3 模板 | 「v3 风格模板应该不采用任何纯文字画面，哪怕用截图」 | 模板未把「禁止纯文字/纯色底画面」写成硬约束；渲染器对非 image 场景用 fallback 图或文字卡 | 模板约束 + 渲染器实现 | 两个 v3 增加禁止项；12-19 每个场景显式分配图片/截图/视频帧；fframes 所有场景都画素材底图 | 已修复（12-19 两条已重渲染） |
| 5 | 风向标 v3 | 「缺少封面的描述，要用图片/视频」 | 模板没有 `cover` 字段，封面被当成普通文字标题场景 | 模板字段缺失 | 增加 `cover`：必须有真实图片/截图/视频首帧，禁止纯文字封面，含构图、动效、兜底 | 已修复 |
| 6 | 风向标版式 | 「别人的框占据中心面积，上下篇幅更大」→ 纠正「是上下留白更少」→「高 70% 吧」 | 窗口尺寸理解反了，先做成 46% 高、上下留白大 | 需求理解 + 渲染参数 | 迭代为宽 89%、高 70%、顶部留白约 5%、底部约 10%，标题下移 | 已修复 |
| 7 | 风向标动效 | 「没有一直扫描这个条的动画」 | 模板和渲染器都写了持续绿色高亮条扫过 | 风格定义 + 渲染实现 | 从 v3 模板删除持续扫描条；渲染器删除 sweep，改为素材切换 + 标记/tag 动画 | 已修复 |
| 8 | 风向标画面 | 「没有遮住一半画面的阴影」 | 竖屏图片场景有底部 45% 深色渐变，非图片场景有整窗米白/深色遮罩 | 渲染实现 | 删除半屏渐变和整窗遮罩；改用文字描边、小标签、局部小底板 | 已修复 |
| 9 | 风向标动效 | 「拥有大量的素材切换动画，以及素材标记、文字 tag 等动画」 | 原版只有高亮扫过和少量贴纸，缺少高频素材切换与标记 | 模板运动语法 + 渲染实现 | 模板新增素材切换滑动/翻页/缩放/裁切、素材编号/来源标记、划重点/数据/趋势 tag；渲染器实现交替滑入、wipe、编号角标、双 tag、贴纸 | 已修复 |
| 10 | 两个风格 | 「为什么两个风格都有这个卡块频繁出现，严重遮挡内容，去掉而且还和色调很不符合」 | 为提升截图上的文字可读性，在 fframes 渲染器里加了全屏/半屏米白或深色卡片底板（标题卡、大数字卡、金句卡、CTA 卡、封面卡） | 渲染实现（过度使用卡块） | 删除所有大面积纯色/半透明卡片底板；文字改用描边/阴影/小标签；两个 v3 增加禁止卡块遮挡规则 | 已修复（12-19 两条已重渲染） |
| 11 | 风向标布局 | 「fengxiangbiao 的部分布局和样式乱了」 | 封面图自带大字与叠加标题重叠；猫贴纸压在字幕条上；空 `c0` 仍显示橙色空标签；白字在白色手机图上变空心 | 渲染实现 + 场景选图 | 封面改用干净主视觉图；标题改深色/强调色加白描边；贴纸移到字幕条上方；空标签隐藏、长标签自动缩放；删大圆环 | 已修复 |
| 12 | 设计/校验链路 | STYLE.md 只写「动效：硬切+缓推」也能通过；storyboard 场景可无动画字段 | `validate_style.py` 只查五节与「动效：」字样；storyboard 原 schema 不强制动画节拍；`pipeline design` 只校验不生成 | skill/工具链校验缺口 | 已加 storyboard v2 动画节拍校验、motion_gate、pipeline `qc` 运动门禁；`style.py apply` 传 `narrative_animation/effects` | 部分修复：`validate_style.py` 对动效具体性的强制仍待补 |
| 13 | 质检链路 | garden QA 已提示多个场景 `nothing moves / still 100%`，仍交付 | `motion-showreel inspect` 明确把运动报告当 review material，不阻断 build；`pipeline qc` 原先只查成片存在；fframes 未接运动检查 | 质检门禁缺失 + 交付流程失误 | 新增 `scripts/design/motion_gate.py` 并接入 pipeline `qc`；12-19 两条均过门禁（91% / 85%） | 部分修复：garden 适配器与 fframes 适配器未内置运动检查 |
| 14 | 工具链/流程 | 修改设计脚本后成片/封面没变；重跑 builder 后横屏成片消失；共享 cargo target 二进制串用；CUDA 链接失败；webp/gif 图片扩展名问题 | `pipeline design` 只校验不执行设计脚本；builder 会重建 fframes 目录；fframes 构建需 CUDA stub、独立 target、图片先转 PNG | 工具链易用性/流程陷阱 | 改为显式执行 `design_1219.py` 再 build/render；构建时指定独立 target 与 stub；PIL 预转 PNG；每次重跑后重新渲染两条 | 已绕过；工具链仍需固化 |
| 15 | 交付规格 | 要求 30s，实际 33.6s；音频未人工试听；竖屏窗口内仍是图片缩放/横移而非真实网页滚动 | 208 字文案配音 33.6s；未做听感验收；素材为静图/视频帧 | 文案时长控制 + 验收缺口 | 已在交付说明中标注 | 未关闭 |

## 二、根因归类

### 1. 渲染实现层（最主要）
- 第一版只做了静态版式与字幕，没有把模板的运动语法写进时间函数。
- 为了可读性又过度加卡块/遮罩，导致遮挡素材、色调不协调。
- 后续需要把「每类场景必须有时间驱动动画」和「禁止大面积卡块」做成渲染器硬规则，而不是靠临时补丁。

### 2. 模板层
- 原 v3 的 `motion_grammar` 偏风格描述，缺少逐场景、逐元素的动画节拍、触发词、时长与层级。
- 缺 `cover` 字段；缺「禁止纯文字画面」「禁止卡块遮挡」等硬约束。
- 已补 `narrative_animation`、`effects`、`cover`、禁止项，但模板字段仍需设计脚本和渲染器真正消费。

### 3. 素材 skill 层
- 采集能力不足：`srcset`、懒加载、截图兜底、视频抽帧、素材上限。
- 已优化，但来源页本身缺图/缺视频时仍会有缺口，必须显式记录原因与过程，不能静默降级。

### 4. 校验与质检层
- `validate_style.py` 只查形式，不查动效是否可施工。
- storyboard 原 schema 不强制动画字段。
- 运动报告不阻断、fframes 无运动 QA、pipeline qc 只查存在。
- 已加 motion_gate 与 storyboard 动画校验，但 style 校验与引擎适配器内置 QA 仍需补齐。

### 5. 流程与交付层
- 看到 `nothing moves` 仍交付，是明确流程失误。
- `pipeline design` 只校验不生成，容易误以为改了脚本就生效。
- 重跑 builder 会清空 fframes 输出，必须重新 render。
- 30s 未严格卡时长，音频未人工试听。

## 三、已落地修改

- 模板：
  - `templates/weekly-ai-roundup/chanpinjun/v3.json`
  - `templates/weekly-ai-roundup/ai-fengxiangbiao/v3.json`
  - 新增叙事动画、特效、封面规范、无纯文字画面、无卡块遮挡、风向标窗口 70% 与素材切换/标记/tag 规则。
- 素材：
  - `scripts/material/material.py`：`srcset` 最大图、懒加载、`screenshot_min`、空白截图回退、视频抽帧、默认素材上限。
  - `skills/kivi-material/SKILL.md`：同步说明。
- 校验/门禁：
  - `scripts/design/motion_gate.py`：新增运动门禁。
  - `scripts/pipeline.py`：`qc` 接入运动门禁。
  - `scripts/design/validate_storyboard.py`：storyboard v2 强制每场至少 2 个动画节拍。
  - `scripts/style/style.py`：`apply` 传 `narrative_animation/effects`。
- 12-19 fframes 工程：
  - `test-artifacts/harvest/aihot-2026-12-19-30s/source/design_1219.py`
  - `test-artifacts/harvest/aihot-2026-12-19-30s/source/build_fframes_1219.py`
  - `test-artifacts/harvest/aihot-2026-12-19-30s/fengxiangbiao-fframes/design/STYLE.md`
  - 每个场景显式分配图片/截图/视频帧；删除卡块与扫描条；窗口 89%×70%；文字描边；贴纸与标签布局修复。

## 四、未关闭问题与风险

1. **12-18 四条旧成片未重渲染**：模板已加动画，但 12-18 的 garden/fframes 四条 90s 成片仍是旧静态版，需要时须重新套模板并出片。
2. **12-19 素材仍有缺口**：新采集 `research3` 中后段条目多为 0 图/0 视频/仅 1 张截图，动态占比 0%；这是来源页本身媒体少，素材 skill 只能记录缺口，仍需人工补录、换来源或截取视频帧。
3. **30s 不严格**：12-19 两条实际 33.6s（208 字口播），如要严格 30.0s 需再压文案并重配音。
4. **音频未人工试听**：只做了时长/响度/运动门禁，未验收音色、BGM、音效触发点。
5. **竖屏窗口内不是真实网页滚动**：目前是图片缩放/横移 + 素材切换模拟，缺少真实录屏或滚动网页。
6. **validate_style 仍偏形式检查**：对「动效是否具体到元素/触发/起止状态」尚未强制。
7. **引擎适配器未内置运动 QA**：garden 的 build/preview/render 未真正接入，fframes 渲染后也未自动跑 inspect；目前靠 pipeline `qc` 的 motion_gate 兜底。
8. **工具链陷阱未固化**：`pipeline design` 只校验不生成；builder 重跑清空 fframes 输出；fframes 需独立 cargo target 与 CUDA stub；图片需预转 PNG。建议写进脚本或检查项，避免再次误操作。

## 五、防复发检查清单

- [ ] 每个场景至少有 2 个动画节拍，且有素材底图，不允许纯文字/纯色底。
- [ ] 渲染器每类场景都有时间驱动变化；build 后先抽帧检查，再跑 motion_gate。
- [ ] 禁止大面积纯色/半透明卡块、半屏阴影、持续扫描条；文字优先描边/阴影/小标签。
- [ ] 风向标窗口：宽 89%、高 70%、顶部约 5%、底部约 10%；贴纸不压字幕。
- [ ] 封面必须有真实图片/截图/视频首帧，叠加标题不与图片自带文字重叠。
- [ ] 素材采集后检查每条的图/视频/截图数量与 `coverage.gaps`，缺口写入复盘。
- [ ] 修改 `design_1219.py` 后必须显式执行脚本，再重新 build + render 两条，不能只跑 `pipeline design`。
- [ ] 交付前确认时长、音频试听、抽帧视觉检查、运动门禁四项全部通过。

## 六、后续修复记录（2026-12-21）

| 编号 | 用户反馈 | 处理 | 状态 |
|---|---|---|---|
| 16 | 需要一套默认动画模板，避免无动画导致 PPT 轮播 | 新增 `packs/default-motion-kit.json` 与 `skills/kivi-design/references/default-motion-kit.md`；kivi-design 强制每场至少 2 个动画节拍，缺模板时兜底 | 已修复 |
| 17 | 素材收集能力差，网络不缺素材，社交媒体内容也可当素材；迁移 agent_reach 及持久化登录数据 | 迁移 `agent-reach` 源码、独立 venv、`~/.agent-reach` 登录态（browser/profile、sessions、tools、config、state、reach-auth*）到 `vendor/agent-reach/`；新增 `scripts/agent_reach.py` 独立入口；新增 `scripts/material/providers/agent_reach.py`，支持抖音/微博/小红书/B站/X/Reddit/YouTube/Web 搜索并直接下载 media_urls | 已修复（项目内独立可用，不依赖全局 HOME） |
| 18 | 缺少封面复刻 skill | 新增 `skills/kivi-cover-reuse/SKILL.md` 与 `scripts/design/validate_cover.py`；封面必须有图片/截图/视频帧、至少 3 个 0-1 秒动效、禁止纯文字封面 | 已修复 |
| 19 | 出现未要求的持续扫描条、持续遮罩，怀疑 kivi-design 全局运动语法有问题 | 清理两个 v3 模板中的扫描线/纸纹/暗角脉冲等效果；kivi-design、style-template、design guide、style-reuse 明确禁止持续扫描条/持续遮罩/半屏阴影/无意义常驻装饰；`validate_style.py` 增加疑似持续扫描/遮罩报错 | 已修复 |
## 七、全链路优化落地（2026-12-21）

1. **设计生成器接入 pipeline**：`pipeline design --generate <脚本>` 自动执行设计脚本并校验；记录 `design_gen`，`pack` 前检查设计脚本是否比 storyboard 新，避免改了脚本不生效。
2. **素材覆盖门禁**：空条目直接失败；`--strict-coverage` 要求至少一半条目有图片/视频；默认 `--backfill` 用 Agent-Reach 按标题补搜最多 3 条；社交截图优先尝试项目内 Agent-Reach 持久化 Profile；素材记录 author/platform/license_note。
3. **storyboard 硬校验**：每场必须有图片/截图/视频帧底图；非 title/cta 场景禁止复用同一素材（除非 reuse_ok）；模板要求封面时必须有 `design/cover.json` 且主视觉存在；highlight 必须在 copy.txt 中；禁止动画节拍出现持续扫描/遮罩/暗角。
4. **时长门禁**：`check_copy.py --target-seconds` 与 `voice` 阶段音频门禁按 ±8% 检查；30s 目标超时提前阻断。
5. **品牌预检**：检查 logo_on_light/dark、watermark、voice ref 文件、theme fonts；`pack` 前自动运行。
6. **音频 QA**：新增 `scripts/design/audio_gate.py`，检查时长、mean/max dB、削波、≥3s 静音段，并输出人工试听节点；`qc` 自动运行并写 `qc/audio_report.json`。
7. **运动门禁（已清理）**：`motion_gate.py` 只查 moving 占比与最长静帧；已删除“最大平坦色块 72%”代理检查（像素平坦块会把正常的大色块信息图/片尾误判成卡块，不能代表是否遮挡素材）。
8. **v3 schema 校验**：`style.py validate` 校验 `cover`、`narrative_animation`、`effects` 与 `asset_manifest` 结构；风格禁忌写在模板 `visual_grammar.forbidden`，不再用通用禁词表拦截。
9. **平台 preset**：新增 `packs/platform-presets.json`（douyin-vertical、generic-horizontal），定义画幅、安全区、字幕行数/字数、封面标题字数。
10. **run_manifest**：`qc` 自动生成 `run_manifest.json`，记录模板/引擎、输入哈希、素材清单、输出哈希、QA 报告与阶段状态。
11. **Agent-Reach 迁移修正**：修复 venv editable `.pth`、`reach-auth.json` 绝对路径、`state.json` opencli prefix、工具 PATH；重新完整复制 npm-global。实测 opencli 2.0.3 可启动；bilibili whoami 当前 upstream_broken（退出码 69），联网登录态验收待后续排查。
