"""项目内独立 Agent-Reach 入口。

使用 vendor/agent-reach 下的源码、独立 venv 和迁移后的持久化登录态，
不读取用户全局 ~/.agent-reach，也不修改全局配置。

用法：
  python scripts/agent_reach.py version
  python scripts/agent_reach.py channels
  python scripts/agent_reach.py <channel> <action> [args...]
  python scripts/agent_reach.py read <url>
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "agent-reach"
HOME = VENDOR / "home"
REPO = VENDOR / "Agent-Reach"
PYTHON = VENDOR / "venv" / "Scripts" / "python.exe"


def build_env() -> dict[str, str]:
    env = os.environ.copy()
    env["HOME"] = str(HOME)
    env["REACH_AUTH_HOME"] = str(HOME / ".agent-reach")
    old = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(REPO) + (os.pathsep + old if old else "")
    # 把迁移过来的原生工具加入 PATH，避免 opencli/node 工具找不到而误判 needs_setup
    tools = HOME / ".agent-reach" / "tools"
    extra = [
        tools / "npm-global",
        tools / "bili-cli" / "venv" / "Scripts",
        tools / "boss-agent-cli" / "venv" / "Scripts",
        tools / "cloakbrowser" / "venv" / "Scripts",
        tools / "ffmpeg" / "bin",
    ]
    env["PATH"] = os.pathsep.join([str(p) for p in extra if p.is_dir()] + [env.get("PATH", "")])
    return env


def main() -> int:
    if not PYTHON.is_file():
        print("缺少 %s；请重新迁移 vendor/agent-reach/venv" % PYTHON, file=sys.stderr)
        return 2
    if not (HOME / ".agent-reach" / "config.yaml").is_file():
        print("缺少 %s；请重新迁移 vendor/agent-reach/home/.agent-reach" % (HOME / ".agent-reach"), file=sys.stderr)
        return 2
    cmd = [str(PYTHON), "-m", "agent_reach.cli", *sys.argv[1:]]
    return subprocess.call(cmd, env=build_env(), cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
