"""项目目录（workdir）与阶段状态：初始化、meta/state、文案锁定、产物判断、下一步。"""
import os
import re
import shutil
from pathlib import Path

from _util import now_iso, read_json, read_text, sha256_file, write_json
from core import brand as brand_assets, config, registry

STAGES = ["script", "brand", "voice", "avatar", "design", "pack", "qc"]


def workspace_root():
    return Path(os.environ.get("KIVI_WORKSPACE", "").strip() or (Path.home() / ".kivi-media"))


def projects_dir():
    return workspace_root() / "projects"


def brands_dir():
    return workspace_root() / "brands"


def default_brand():
    return (config.get("brand.default") or "").strip() or None


def resolve_brand(ref, workdir=None):
    ref = ref or default_brand()
    if not ref:
        return None
    p = Path(ref).expanduser()
    if p.is_absolute():
        return p
    cands = [brands_dir() / ref, Path.cwd() / ref]
    if workdir:
        cands.append(Path(workdir) / ref)
    for c in cands:
        if c.exists():
            return c
    return brands_dir() / ref


def slugify(text):
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", (text or "").strip()).strip("-")
    return s[:32] or "project"


def _unique_dir(base):
    if not base.exists():
        return base
    for i in range(2, 100):
        cand = base.with_name("%s-%d" % (base.name, i))
        if not cand.exists():
            return cand
    return base


def init_workdir(title="", copy=None, brand=None, engine=None, aspect="16:9",
                 duration=None, workdir=None, avatar=None):
    brand = brand or default_brand()
    if workdir:
        wd = Path(workdir).expanduser().resolve()
    else:
        stamp = now_iso()[:10].replace("-", "")
        name = slugify(title or (Path(copy).stem if copy else "project"))
        wd = _unique_dir(projects_dir() / ("%s-%s" % (stamp, name)))
    for sub in ("out", "avatar", "design", "package", "final", "qc", "assets"):
        (wd / sub).mkdir(parents=True, exist_ok=True)
    if copy:
        src = Path(copy).expanduser()
        if not src.is_file():
            raise SystemExit("找不到文案文件：%s" % src)
        dst = wd / "copy.txt"
        if src.resolve() != dst.resolve():
            shutil.copyfile(src, dst)
    copy_path = wd / "copy.txt"
    copy_sha = sha256_file(copy_path, 16) if copy_path.is_file() else None
    title = title or (read_text(copy_path).strip().splitlines()[0][:40] if copy_path.is_file() and read_text(copy_path).strip() else "")
    meta = {
        "version": 1,
        "title": title,
        "copy_sha256": copy_sha,
        "brand": brand,
        "engine": engine,
        "avatar": avatar,
        "aspect": aspect,
        "duration_target": duration,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    write_json(wd / "meta.json", meta)
    if not (wd / "state.json").is_file():
        write_json(wd / "state.json", {"version": 1, "stages": {}, "approvals": {}})
    root = workspace_root()
    root.mkdir(parents=True, exist_ok=True)
    write_json(root / "latest.json", {"workdir": str(wd)})
    return wd, meta


def load_meta(wd):
    return read_json(Path(wd) / "meta.json", {}) or {}


def save_meta(wd, meta):
    meta["updated_at"] = now_iso()
    write_json(Path(wd) / "meta.json", meta)


def load_state(wd):
    return read_json(Path(wd) / "state.json", {"version": 1, "stages": {}, "approvals": {}}) or {"version": 1, "stages": {}, "approvals": {}}


def save_state(wd, state):
    write_json(Path(wd) / "state.json", state)


def record_stage(wd, stage, status="done", outputs=None, input_hash=None, note=None):
    state = load_state(wd)
    entry = {"status": status, "updated_at": now_iso()}
    if outputs is not None:
        entry["outputs"] = outputs
    if input_hash is not None:
        entry["input_hash"] = input_hash
    if note:
        entry["note"] = note
    state.setdefault("stages", {})[stage] = entry
    save_state(wd, state)


def record_approval(wd, gate, user_words, **extra):
    state = load_state(wd)
    rec = {"approved_at": now_iso(), "user_words": user_words}
    rec.update(extra)
    state.setdefault("approvals", {})[gate] = rec
    save_state(wd, state)
    return rec


def copy_sha(wd):
    p = Path(wd) / "copy.txt"
    return sha256_file(p, 16) if p.is_file() else None


def copy_locked(wd):
    lock = Path(wd) / "copy.sha256"
    if not lock.is_file():
        return False
    return lock.read_text(encoding="utf-8").strip() == copy_sha(wd)


def lock_copy(wd, user_words):
    h = copy_sha(wd)
    if not h:
        raise SystemExit("缺少 copy.txt，无法锁定文案")
    (Path(wd) / "copy.sha256").write_text(h + "\n", encoding="utf-8")
    meta = load_meta(wd)
    meta["copy_sha256"] = h
    save_meta(wd, meta)
    return record_approval(wd, "copy", user_words, copy_sha256=h)


def ensure_script_json(wd):
    """script.json 缺失时从 copy.txt 生成最小结构（句子切分），供下游与校验使用。"""
    p = Path(wd) / "script.json"
    if p.is_file():
        return p
    text = read_text(Path(wd) / "copy.txt")
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?…])", text) if s.strip()]
    data = {"version": 1, "title": load_meta(wd).get("title", ""), "chapters": [], "sentences": sentences,
            "keywords": [], "readHints": {}}
    write_json(p, data)
    return p


def brand_ready(brand_dir):
    if not brand_dir:
        return False
    b = Path(brand_dir)
    if not all((b / f).is_file() for f in ("brand.json", "theme.json")):
        return False
    char = brand_assets.resolve_character(b)
    return char["presenter"].is_file() and char["voice"].is_file()


def stage_status(wd):
    wd = Path(wd)
    meta = load_meta(wd)
    state = load_state(wd)
    engine_id = meta.get("engine")
    entry = registry.get_engine(engine_id) if engine_id else None
    brand_dir = resolve_brand(meta.get("brand"), wd)

    def f(*parts):
        return (wd.joinpath(*parts)).is_file()

    script_done = f("copy.txt") and f("script.json") and copy_locked(wd)
    brand_done = brand_ready(brand_dir)
    voice_done = f("out", "merged.wav") and f("out", "words.json")
    if meta.get("avatar") == "none" or (entry is not None and not entry.get("needs_avatar")):
        avatar_state = "skipped"
    elif f("avatar", "final_avatar.mp4"):
        avatar_state = "done"
    else:
        avatar_state = "pending"
    design_done = f("design", "storyboard.json")
    pack_done = f("package", "out", "main.mp4")
    finals = sorted(p.name for p in (wd / "final").glob("*.mp4")) if (wd / "final").is_dir() else []
    qc_done = bool(finals)

    stages = {
        "script": {"status": "done" if script_done else "pending", "copy_locked": copy_locked(wd)},
        "brand": {"status": "done" if brand_done else "pending", "brand": str(brand_dir) if brand_dir else None},
        "voice": {"status": "done" if voice_done else "pending"},
        "avatar": {"status": avatar_state},
        "design": {"status": "done" if design_done else "pending"},
        "pack": {"status": "done" if pack_done else "pending", "engine": engine_id or registry.default_engine()},
        "qc": {"status": "done" if qc_done else "pending", "final_files": finals},
    }
    stage = "done"
    for name in STAGES:
        st = stages[name]["status"]
        if st == "pending":
            stage = name
            break
    commands = {
        "script": "python scripts/pipeline.py script --workdir %s" % wd,
        "brand": "python scripts/pipeline.py brand --workdir %s" % wd,
        "voice": "python scripts/pipeline.py voice --workdir %s" % wd,
        "avatar": "python scripts/pipeline.py avatar --workdir %s" % wd,
        "design": "python scripts/pipeline.py design --workdir %s" % wd,
        "pack": "python scripts/pipeline.py pack --workdir %s" % wd,
        "qc": "python scripts/pipeline.py qc --workdir %s" % wd,
    }
    return {
        "project_dir": str(wd),
        "title": meta.get("title", ""),
        "copy_sha256": copy_sha(wd),
        "copy_locked": copy_locked(wd),
        "brand": str(brand_dir) if brand_dir else None,
        "engine": engine_id or registry.default_engine(),
        "stages": stages,
        "stage": stage,
        "next": "全部阶段完成，可交付；要改哪一段从那一阶段重做" if stage == "done" else "运行下一步：" + commands[stage],
        "next_command": None if stage == "done" else commands[stage],
        "approvals": state.get("approvals", {}),
    }


def list_projects():
    rows = []
    root = projects_dir()
    if not root.is_dir():
        return rows
    for d in sorted(root.iterdir()):
        if (d / "meta.json").is_file():
            st = stage_status(d)
            rows.append({"id": d.name, "workdir": str(d), "title": st["title"], "stage": st["stage"]})
    return rows


def latest_workdir():
    latest = read_json(workspace_root() / "latest.json", {}) or {}
    return latest.get("workdir")
