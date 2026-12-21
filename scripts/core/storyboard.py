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


def validate(data, engine_id=None, copy_path=None, workdir=None):
    """返回 (errors, warnings)。"""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["storyboard 必须是 JSON 对象"], []
    if data.get("version") not in (1, 2):
        errors.append("version 必须为 1 或 2")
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
    wd = Path(workdir) if workdir else None
    image_owner = {}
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
        # 每场必须有真实底图/素材，禁止纯文字画面；同一素材默认不允许跨非标题场景重复
        img = content.get("image") or content.get("image_path")
        if not img:
            assets = sc.get("assets") or content.get("assets") or content.get("images")
            if isinstance(assets, list) and assets:
                a0 = assets[0]
                img = a0.get("path") if isinstance(a0, dict) else str(a0)
            elif isinstance(assets, str):
                img = assets
        if not img and stype != "presenter":
            errors.append("场景 %s（%s）缺少图片/截图/视频帧底图：禁止纯文字/纯色底画面" % (sid, stype))
        if img:
            ip = Path(str(img))
            if wd is not None and not ip.is_absolute():
                ip = wd / ip
            if wd is not None and not ip.is_file():
                errors.append("场景 %s 的素材文件不存在：%s" % (sid, img))
            key = str(ip.resolve()) if ip.exists() else str(img)
            if key in image_owner:
                owner_sid, owner_type = image_owner[key]
                allowed = stype in ("title", "cta") or owner_type in ("title", "cta") or sc.get("reuse_ok") or content.get("reuse_ok")
                if not allowed:
                    errors.append("场景 %s 与 %s 复用同一素材 %s；请换图或显式标 reuse_ok" % (sid, owner_sid, img))
            else:
                image_owner[key] = (sid, stype)
        if data.get("version", 1) >= 2:
            anim = sc.get("animation")
            if not isinstance(anim, list) or len(anim) < 2:
                errors.append("场景 %s 缺少 animation（v2 每场至少 2 个动画节拍）" % sid)
            else:
                for j, beat in enumerate(anim):
                    if not isinstance(beat, dict):
                        errors.append("场景 %s animation[%d] 必须是对象" % (sid, j))
                        continue
                    if not beat.get("element") or not beat.get("action"):
                        errors.append("场景 %s animation[%d] 缺 element 或 action" % (sid, j))
                    if not beat.get("trigger"):
                        errors.append("场景 %s animation[%d] 缺 trigger" % (sid, j))
                    blob = "%s %s %s" % (beat.get("element") or "", beat.get("action") or "", beat.get("trigger") or "")
                    if any(w in blob for w in ("持续扫描", "扫描条", "扫描线", "持续遮罩", "全程遮罩", "半屏阴影", "整屏渐变", "暗角")) and "禁止" not in blob:
                        errors.append("场景 %s animation[%d] 使用了禁止的持续装饰动画：%s" % (sid, j, blob[:80]))
    # 封面：模板要求封面时必须有 cover.json，且主视觉文件存在
    if wd is not None:
        cover_path = wd / "design" / "cover.json"
        st_path = wd / "design" / "style-template.json"
        cover_required = False
        if st_path.is_file():
            try:
                st = json.loads(st_path.read_text(encoding="utf-8"))
                cover_required = bool((st.get("cover") or {}).get("required"))
            except Exception:
                pass
        if cover_required and not cover_path.is_file():
            errors.append("模板要求封面但缺少 design/cover.json（按 kivi-cover-reuse 生成）")
        if cover_path.is_file():
            try:
                cover = json.loads(cover_path.read_text(encoding="utf-8"))
                vs = (cover.get("visual_source") or {})
                cp = str(vs.get("path") or "")
                if not cp:
                    errors.append("design/cover.json 缺 visual_source.path（封面必须有图片/截图/视频帧）")
                else:
                    cpp = Path(cp) if Path(cp).is_absolute() else wd / cp
                    if not cpp.is_file():
                        errors.append("design/cover.json 的主视觉文件不存在：%s" % cp)
            except Exception as exc:
                errors.append("design/cover.json 解析失败：%s" % exc)
    # 字幕高亮词必须能在文案中找到
    if copy_norm:
        for term in ((data.get("captions") or {}).get("highlight") or []):
            if term and normalize_text(term) not in copy_norm:
                errors.append("captions.highlight 不在 copy.txt 中：%s" % term)
    return errors, warnings
