"""storyboard.json 校验：结构、章节、场景类型、atKey 是否在文案中、引擎是否支持。"""
import json
from pathlib import Path

from _util import normalize_text, read_text
from core import registry

SKILL_ROOT = Path(__file__).resolve().parents[2]
SCENE_TYPES_PATH = SKILL_ROOT / "packs" / "scene-types.json"


def load_scene_types():
    with open(SCENE_TYPES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_storyboard(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate(data, engine_id=None, copy_path=None):
    """返回 (errors, warnings)。"""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["storyboard 必须是 JSON 对象"], []
    if data.get("version") != 1:
        errors.append("version 必须为 1")
    meta = data.get("meta") or {}
    for key in ("title", "aspect", "fps"):
        if not meta.get(key):
            errors.append("meta.%s 缺失" % key)

    copy_norm = ""
    if copy_path and Path(copy_path).is_file():
        copy_norm = normalize_text(read_text(copy_path))

    chapters = data.get("chapters") or []
    if not chapters:
        warnings.append("chapters 为空，无法生成分段时间轴")
    chapter_ids = set()
    for i, ch in enumerate(chapters):
        cid = ch.get("id")
        if not cid:
            errors.append("chapters[%d] 缺 id" % i)
            continue
        if cid in chapter_ids:
            errors.append("章节 id 重复：%s" % cid)
        chapter_ids.add(cid)
        if not ch.get("name"):
            errors.append("章节 %s 缺 name" % cid)
        start_key = ch.get("startKey") or ""
        if not start_key:
            errors.append("章节 %s 缺 startKey" % cid)
        elif copy_norm and normalize_text(start_key) not in copy_norm:
            errors.append("章节 %s 的 startKey 不在 copy.txt 中：%s" % (cid, start_key))

    types_def = load_scene_types().get("types", {})
    scenes = data.get("scenes") or []
    if not scenes:
        errors.append("scenes 不能为空")
    entry = registry.get_engine(engine_id) if engine_id else None
    supported = None
    if entry and entry.get("scene_types"):
        supported = set(entry["scene_types"])
    seen = set()
    for i, sc in enumerate(scenes):
        sid = sc.get("id") or "#%d" % (i + 1)
        if not sc.get("id"):
            errors.append("scenes[%d] 缺 id" % i)
        elif sid in seen:
            errors.append("场景 id 重复：%s" % sid)
        seen.add(sid)
        if sc.get("chapter") not in chapter_ids:
            errors.append("场景 %s 的 chapter 不存在：%s" % (sid, sc.get("chapter")))
        stype = sc.get("type")
        if stype not in types_def:
            errors.append("场景 %s 的类型未知：%s" % (sid, stype))
            continue
        if supported is not None and stype != "custom" and stype not in supported:
            errors.append("场景 %s 的类型 %s 不被引擎 %s 支持" % (sid, stype, engine_id))
        at_key = sc.get("atKey") or ""
        if not at_key:
            errors.append("场景 %s 缺 atKey" % sid)
        elif copy_norm and normalize_text(at_key) not in copy_norm:
            errors.append("场景 %s 的 atKey 不在 copy.txt 中：%s" % (sid, at_key))
        content = sc.get("content") or {}
        for req in types_def.get(stype, {}).get("required_content", []):
            if content.get(req) in (None, "", [], {}):
                errors.append("场景 %s（%s）缺 content.%s" % (sid, stype, req))
        if not sc.get("content") and stype != "presenter":
            warnings.append("场景 %s 没有 content" % sid)
    return errors, warnings
