---
name: skills-lib
description: skills_lib skill 枢纽的统一入口。在任意项目安装或更新 skill、同步 AGENTS.md，以及在 skills_lib 仓库内收录或维护 skill、更新 catalog/registry 与 vendored 上游、提交推送时使用。
---

# skills_lib

`skills_lib` 是跨项目 skill 枢纽：`skills/` 是自有 skill 的唯一副本，`catalog/` 是外部 skill 仓库索引，根 `AGENTS.md` 是通用工作准则模板。仓库源 https://github.com/Tom-575/skills_lib。

## 会话开始

1. 读 `CATALOG.md`，只打开与当前任务相关的 `catalog/*.md`。
2. 确认装了什么、装在哪时读 `registry.json`。
3. 要改 skill 才进 `skills/`；`vendored/` 只读。

已录入的外部仓库（细节见对应 `catalog/*.md`）：

- pstack → `catalog/cursor-pstack.md`（本地 `vendored/cursor-plugins`）
- mattpocock/skills → `catalog/mattpocock-skills.md`
- addyosmani/agent-skills → `catalog/addyosmani-agent-skills.md`
- cli-anything → `catalog/cli-anything.md`（生成器已复制为自有 `skills/cli-anything`）

## 操作分支

首次在新环境使用前，先全局装本 skill：`npx skills add Tom-575/skills_lib --skill skills-lib -g -y`。

统一入口：`./scripts/skills-lib.ps1 <install|update|sync|maintain>`。

### 安装 skill 到项目

1. 确认 `skills/<name>/SKILL.md` 存在；不存在先走「维护 skills_lib」。
2. 项目根执行 `npx skills add Tom-575/skills_lib --skill <name> -g -y`；或本机仓库执行 `./scripts/skills-lib.ps1 install -TargetDir <项目 skills 目录> -Skills <name>`。
3. 完成条件：目标目录有 `<name>/SKILL.md`，agent 能列出该 skill。

### 更新项目里的 skill

1. 执行 `./scripts/skills-lib.ps1 update -TargetDir <目录>`；可加 `-WithVendored` 同步上游 clone，直连失败加 `-Proxy http://127.0.0.1:7897`。
2. 未传 `-TargetDir` 时只做 `git pull --ff-only`，再自行重跑安装步骤。
3. 完成条件：目标 skill 内容与 `skills/<name>` 一致。

### 同步 AGENTS.md 到项目

1. 执行 `./scripts/skills-lib.ps1 sync -Project <项目根目录>`；只同步通用准则，项目专属导航留在项目自己的 skill 或文档。
2. 完成条件：项目 `AGENTS.md` 与源文件一致。

### 维护 skills_lib

- 新增自有 skill：`skills/<name>/SKILL.md`；草稿放 `skills/_inbox/`。
- 新增外部仓库：按 `catalog/_template.md` 建 `catalog/<id>.md`，同步更新 `CATALOG.md` 与 `registry.json`。
- 修改外部 skill：先复制到 `skills/`，在 `CATALOG.md` 标为自有；`vendored/` 保持只读。
- 更新上游 clone：`./scripts/skills-lib.ps1 update -WithVendored`（或 `./scripts/sync.ps1`）。
- 提交推送：提交信息用 `type(scope): subject`，直连失败加代理 `127.0.0.1:7897`。
- 完成条件：`./scripts/skills-lib.ps1 maintain` 通过（registry 可解析、catalog 文件齐全、CATALOG 与 skills 一致）。

## 规则

- `vendored/`、`.env*` 不读不改；密钥不写进任何索引。
- 同一 agent 不既装插件又复制同名 skill，避免出现两份。
- 命令细节以 `README.md` 与 `scripts/` 为准。
