"""引擎注册表：读取 engines/registry.json，解析上游路径，检查可用性。"""
import os
import shutil
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = SKILL_ROOT / "engines" / "registry.json"


def load_registry():
    import json
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def list_engines():
    return load_registry().get("engines", [])


def default_engine():
    return load_registry().get("default", "remotion-sticker")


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
    missing_bins = [b for b in bins if not shutil.which(b)]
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
