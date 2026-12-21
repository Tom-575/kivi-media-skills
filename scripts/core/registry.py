"""引擎注册表：读取 engines/registry.json，解析上游路径，检查/安装引擎。"""
import os
import shutil
import subprocess
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = SKILL_ROOT / "engines" / "registry.json"


def find_bin(name):
    """在 PATH 与 ~/.cargo/bin 里找可执行文件（Rust 工具链默认不在 PATH）。"""
    exe = shutil.which(name)
    if exe:
        return exe
    bin_dir = Path.home() / ".cargo" / "bin"
    for cand in (bin_dir / (name + ".exe"), bin_dir / name):
        if cand.is_file():
            return str(cand)
    return None


def load_registry():
    import json
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def list_engines():
    return load_registry().get("engines", [])


def default_engine():
    return load_registry().get("default", "remotion-sticker")


def default_install():
    """开箱默认安装的引擎（除内置外）：registry.json 的 default_install。"""
    return load_registry().get("default_install", ["remotion-sticker"])


def get_engine(engine_id):
    for e in list_engines():
        if e.get("id") == engine_id:
            return e
    return None


def resolve_upstream(entry):
    """按 环境变量 → engines/<id>/upstream → 本包同级目录 → cwd/repos 查找上游仓库。"""
    up = entry.get("upstream") or {}
    repo = up.get("repo")
    sub = up.get("subpath")
    env_name = "KIVI_ENGINE_" + entry["id"].upper().replace("-", "_")
    cands = []
    if os.environ.get(env_name):
        cands.append(Path(os.environ[env_name]))
    cands.append(SKILL_ROOT / "engines" / entry["id"] / "upstream")
    if repo:
        cands += [
            SKILL_ROOT.parent / repo,
            Path.cwd() / repo,
            Path.cwd() / "repos" / repo,
        ]
    for c in cands:
        p = c / sub if sub else c
        try:
            if p.exists():
                return p.resolve()
        except OSError:
            continue
    return None


def check_engine(entry):
    upstream = resolve_upstream(entry)
    bins = (entry.get("requires") or {}).get("bins", [])
    missing_bins = [b for b in bins if not find_bin(b)]
    adapter = SKILL_ROOT / entry.get("adapter", "")
    adapter_ok = adapter.is_file()
    if entry.get("builtin"):
        ok = adapter_ok and not missing_bins
    else:
        ok = bool(upstream) and adapter_ok and not missing_bins
    return {
        "id": entry["id"],
        "name": entry.get("name", entry["id"]),
        "kind": entry.get("kind", "render"),
        "ok": ok,
        "builtin": bool(entry.get("builtin")),
        "needs_avatar": bool(entry.get("needs_avatar", False)),
        "upstream": str(upstream) if upstream else None,
        "missing_bins": missing_bins,
        "adapter": str(adapter),
        "provides": entry.get("provides", []),
        "scene_types": entry.get("scene_types", []),
    }


def check_all():
    return [check_engine(e) for e in list_engines()]


def install_dir(entry):
    return SKILL_ROOT / "engines" / entry["id"] / "upstream"


def install_engine(entry, source=None, force=False):
    """把上游仓库装进 engines/<id>/upstream/：优先 --source 本地目录，否则 git clone url。"""
    up = entry.get("upstream") or {}
    if not up:
        return {"id": entry["id"], "status": "builtin", "detail": "内置，无需下载"}
    target = install_dir(entry)
    if target.is_dir() and any(target.iterdir()) and not force:
        return {"id": entry["id"], "status": "skipped", "path": str(target), "detail": "已安装"}
    repo = up.get("repo")
    sub = up.get("subpath")
    src = Path(source) / repo if source and repo else None
    if src and src.is_dir():
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(src, target, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        how = "copy:%s" % src
    elif up.get("url"):
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["git", "clone", "--depth", "1", up["url"], str(target)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("git clone 失败：%s" % (r.stderr or r.stdout).strip()[:200])
        how = "git:%s" % up["url"]
    else:
        raise RuntimeError("没有下载源：传 --source <本地仓库目录>，或在 registry.json 的 upstream.url 填仓库地址")
    need = target / sub if sub else target
    if not need.exists():
        raise RuntimeError("安装后找不到 %s" % need)
    return {"id": entry["id"], "status": "installed", "path": str(target), "how": how}
