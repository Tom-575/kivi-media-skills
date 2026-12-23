# 内核与产品仓库同步规范

内核仓库（本仓库）负责能力，产品仓库负责桌面壳、前端与分发。两仓分开维护，只通过版本化接口同步。

## 职责边界

| 仓库 | 负责 | 不负责 |
|---|---|---|
| 内核（本仓库） | `scripts/` 流水线与门禁、`skills/`、`engines/` 适配器、`packs/`、`templates/`、`template doctor` | 界面、任务队列、安装器、打包产物 |
| 产品（新仓库） | 桌面壳、前端、Job Engine、AgentAdapter、打包白名单、安装器 | 改写内核逻辑、直接改 `core/` 内文件 |

产品仓库通过 git submodule 引用本仓库，固定在某个 tag 上。

## 资产归属矩阵

每个资产只有一个 owner，另一方只消费不改写。

| 资产 | Owner | 另一方怎么用 |
|---|---|---|
| `scripts/` 流水线与门禁 | 内核 | 产品只通过 CLI 调用 |
| `skills/` | 内核 | 打包时白名单拷贝 |
| `packs/` | 内核 | 打包拷贝 |
| `templates/`（含 `drafts/`、`covers/`） | 内核 | 产品只读快照，打包只取 `product_ready` 模板 |
| `references/` | 内核 | 产品不依赖 |
| `engines/` 适配器与 `registry.json` | 内核 | 打包拷贝适配器，上游按需安装 |
| `authoring/` 复刻与采集 | 内核 | 产品不打包 |
| `job.json`、事件流 JSONL、`storyboard.json`、模板 schema | 内核定义 | 产品按 schema 消费，改 schema 走内核发版 |
| 用户数据 `~/.kivi-media` | 内核 `config.py` 定义格式 | 产品通过 CLI 读写，不直接改文件 |
| 桌面壳、前端、Job Engine、AgentAdapter、安装器、打包脚本 | 产品 | 内核不感知 |
| `tests/` | 各自 | 产品另加 contract 测试校验 pinned 内核 |

红线：产品仓库不出现 `SKILL.md` 或 `kivi-*`；内核仓库不出现界面、进程管理、安装器代码。

## 唯一接口面

产品只能依赖下列入口，其余路径视为内部实现，可随时调整：

- `scripts/pipeline.py` 子命令与 `--json` 末行 JSON 结构
- `scripts/style/style.py`、`scripts/material/material.py`、`scripts/config.py`、`scripts/engines.py` 的 CLI
- `scripts/design/*_gate.py` 退出码与 `error` / `next` 字段
- 模板 schema（`templates/_schema.md`）与 `product_ready` 标记
- 任务单 `job.json` 与事件流 JSONL 结构
- 带 `product_ready: true` 且通过 `template doctor` 的模板

新增接口先写进本节再实现。

## 版本与变更分级

本仓库用语义化版本 tag：`vMAJOR.MINOR.PATCH`。每个 tag 对应一条 `CHANGELOG.md` 记录。

| 级别 | 触发条件 | 产品侧动作 |
|---|---|---|
| PATCH | 修 bug，不改 CLI 参数、输出字段、schema | 可直接升级 |
| MINOR | 新增可选参数、可选字段、新模板、新引擎 | 升级并跑 contract 测试 |
| MAJOR | 删改 CLI 参数、输出字段、`job.json`、事件流、模板 schema | 先改产品代码，再升级 pin |

兼容规则：

- 新增字段必须可选且有默认值，旧调用方不传也能跑。
- 删除或重命名字段前，先在一个 MINOR 版本标 deprecated，再在下一个 MAJOR 删除。
- 模板 schema 破坏性变更必须附带迁移脚本，并由 `template doctor` 在打包前拦截旧模板。
- 模板版本只增不覆盖，索引由 `templates/index.json` 统一维护。

## 同步流程

内核侧发版：

1. 改动合并到主分支，`tests/` 通过。
2. 更新 `CHANGELOG.md`，打 tag。
3. 若涉及接口面，在 tag 说明里写清级别与产品侧改动点。

产品侧升级：

1. 改 submodule 指向新 tag。
2. 跑产品仓库的 contract 测试（按唯一接口面逐项校验）。
3. 跑打包脚本，确认白名单产物不含 `authoring/`、`repos/`、`test-artifacts/`。
4. 用打包产物做一次冒烟出片，通过后提交 pin 变更。

热修：只允许 PATCH 级改动，内核打 patch tag，产品改 pin，不夹带功能。

## 打包白名单

产品打包脚本从 pinned core 只拷贝：

```
scripts/  skills/  engines/  packs/  templates/  references/
```

`templates/` 打包时只保留 `product_ready: true` 且通过 `template doctor` 的模板，`drafts/` 不进包。

不打包：`authoring/`、`repos/`、`tests/`、`vendor/`、`_trash/`、`ffmpeg.exe`、`.popost/`。

## 禁止事项

- 产品仓库不得修改 `core/` 内文件；需要改动时提回内核仓库走发版流程。
- 内核仓库不感知产品 UI、端口、进程管理。
- 产品不得绕过 `template doctor` 直接收录模板。
- 两边不得各自维护同一份脚本或 schema 的副本。
