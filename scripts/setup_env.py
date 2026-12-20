"""检查环境依赖与引擎可用状态（只检查，不自动安装重依赖）。

  python scripts/setup_env.py --stage all
  python scripts/setup_env.py --stage pack --check
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import registry  # noqa: E402

REQUIRED = {
    "script": ["python"],
    "voice": ["python"],
    "avatar": ["python", "ffmpeg"],
    "pack": ["python", "ffmpeg", "node"],
    "all": ["python", "ffmpeg", "node", "git"],
}
HINTS = {
    "python": "安装 Python ≥3.10",
    "ffmpeg": "安装 ffmpeg 并加入 PATH（或 pip install imageio-ffmpeg）",
    "node": "安装 Node.js（白板引擎需要 ≥22）并加入 PATH",
    "git": "安装 Git",
    "cargo": "安装 Rust 工具链（仅 fframes 引擎需要）",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=list(REQUIRED), default="all")
    ap.add_argument("--check", action="store_true", help="只检查（默认行为）")
    a = ap.parse_args()
    checks = {
        "python": {"ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
    }
    for b in ("ffmpeg", "node", "git", "cargo"):
        exe = shutil.which(b)
        checks[b] = {"ok": bool(exe), "detail": exe or ""}
    missing = [k for k in REQUIRED[a.stage] if not checks[k]["ok"]]
    engines = registry.check_all()
    _cli.report(stage=a.stage, checks=checks, missing=missing, installed=[], engines=engines,
                next="python scripts/engines.py list 查看引擎；缺上游仓库时按 references/routing.md 准备")
    for k, v in checks.items():
        print("[%s] %-7s %s" % ("ok" if v["ok"] else "缺", k, v["detail"]))
    ok_engines = [e["id"] for e in engines if e["ok"]]
    print("可用引擎：%s" % (", ".join(ok_engines) or "无"))
    if missing:
        print("缺少依赖：")
        for k in missing:
            print("  - %s：%s" % (k, HINTS.get(k, "")))
        _cli.fail(_cli.DEPS, "缺少依赖：%s" % "、".join(missing))


if __name__ == "__main__":
    _cli.run(main)
