"""环境检查与一键安装（除引擎外默认装好；引擎按需下载）。

  python scripts/setup_env.py --stage all                 # 只检查
  python scripts/setup_env.py --install                   # 装 Python 依赖 + 默认配置 + 默认引擎(remotion-sticker)
  python scripts/setup_env.py --install --engines fframes,web-video-presentation
  python scripts/setup_env.py --install --source E:/path/to/repos   # 从本地仓库目录装引擎
"""
import argparse
import importlib
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from _util import find_ffmpeg  # noqa: E402
from core import config, registry  # noqa: E402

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
# Python 依赖：包名 → import 名
PY_DEPS = {
    "edge-tts": "edge_tts",
    "aiohttp": "aiohttp",
    "imageio-ffmpeg": "imageio_ffmpeg",
    "pillow": "PIL",
    "numpy": "numpy",
}


def check_env():
    checks = {
        "python": {"ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
    }
    checks["ffmpeg"] = {"ok": bool(find_ffmpeg()), "detail": find_ffmpeg() or ""}
    for b in ("node", "git", "cargo"):
        exe = registry.find_bin(b)
        checks[b] = {"ok": bool(exe), "detail": exe or ""}
    missing_pkgs = [pkg for pkg, mod in PY_DEPS.items() if not _has_module(mod)]
    return checks, missing_pkgs


def _has_module(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:  # noqa: BLE001
        return False


def install_py_deps(missing):
    done = []
    for pkg in missing:
        r = subprocess.run([sys.executable, "-m", "pip", "install", pkg])
        if r.returncode == 0:
            done.append(pkg)
        else:
            print("pip install 失败：%s" % pkg)
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=list(REQUIRED), default="all")
    ap.add_argument("--check", action="store_true", help="只检查（默认行为）")
    ap.add_argument("--install", action="store_true", help="安装 Python 依赖、默认配置与默认引擎")
    ap.add_argument("--engines", default="", help="要安装的引擎 id，逗号分隔；不给则装 registry 的 default_install")
    ap.add_argument("--source", help="本地上游仓库目录（离线安装用）")
    ap.add_argument("--no-engines", action="store_true", help="只装依赖与配置，不装引擎")
    a = ap.parse_args()

    installed = []
    if a.install:
        checks, missing_pkgs = check_env()
        if missing_pkgs:
            print("安装 Python 依赖：%s" % "、".join(missing_pkgs))
            installed = install_py_deps(missing_pkgs)
        if config.ensure_file():
            print("已写入默认配置：%s（TTS=edge 免费线上；数字人/生图/视频后端为空）" % config.config_path())
        if not a.no_engines:
            ids = [x.strip() for x in a.engines.split(",") if x.strip()] or registry.default_install()
            for eid in ids:
                entry = registry.get_engine(eid)
                if not entry:
                    print("未知引擎：%s" % eid)
                    continue
                try:
                    row = registry.install_engine(entry, source=a.source)
                    print("引擎 %-26s %s" % (eid, row["status"]))
                except Exception as e:  # noqa: BLE001
                    print("引擎 %s 安装失败：%s" % (eid, e))

    checks, missing_pkgs = check_env()
    missing = [k for k in REQUIRED[a.stage] if not checks[k]["ok"]]
    engines = registry.check_all()
    _cli.report(stage=a.stage, checks=checks, missing=missing, missing_pkgs=missing_pkgs,
                installed=installed, engines=engines,
                next="python scripts/engines.py list 查看引擎；python scripts/config.py show 查看后端配置")
    for k, v in checks.items():
        print("[%s] %-7s %s" % ("ok" if v["ok"] else "缺", k, v["detail"]))
    if missing_pkgs:
        print("缺 Python 包：%s（运行 --install 自动装）" % "、".join(missing_pkgs))
    ok_engines = [e["id"] for e in engines if e["ok"]]
    print("可用引擎：%s" % (", ".join(ok_engines) or "无"))
    if missing:
        print("缺少依赖：")
        for k in missing:
            print("  - %s：%s" % (k, HINTS.get(k, "")))
        _cli.fail(_cli.DEPS, "缺少依赖：%s" % "、".join(missing))


if __name__ == "__main__":
    _cli.run(main)
