"""storyboard.json 校验：结构、章节、场景类型、atKey 是否在文案中、引擎是否支持。

version 3 起增加两类强制契约：
- media[]：每场必须有真实图片/视频/截图/视频帧作底层素材（presenter 除外），禁拍脑袋纯文字卡；
- beats[]：每场至少 2 个运动节拍，且必须引用 packs/motion-kit.json 的 primitive。
"""
import json
from pathlib import Path

from _util import normalize_text, read_text
from core import registry

SKILL_ROOT = Path(__file__).resolve().parents[2]
SCENE_TYPES_PATH = SKILL_ROOT / "packs" / "scene-types.json"
MOTION_KIT_PATH = SKILL_ROOT / "packs" / "motion-kit.json"
MEDIA_TYPES = ("image", "video", "screenshot", "frame", "gif", "avatar")
MEDIA_ROLES = ("background", "evidence", "broll", "insert", "presenter", "sticker", "infographic", "annotation")
BEAT_LAYERS = ("media", "main", "follow", "ground", "overlay")
FORBIDDEN_DECOR = ("扫描条", "扫描线", "激光线", "常驻遮罩", "暗角", "半屏阴影", "整屏渐变")
FORBIDDEN_DECOR_EN = ("scanline", "scan line", "scanning bar", "persistent vignette", "constant overlay")


def load_scene_types():
    with open(SCENE_TYPES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_motion_kit():
    if not MOTION_KIT_PATH.is_file():
        return {}
    with open(MOTION_KIT_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _research_index(wd):
    """读取 assets/research/*/manifest.json，返回已登记素材路径 -> {url, source, batch}。"""
    idx = {}
    rdir = Path(wd) / "assets" / "research"
    if not rdir.is_dir():
        return idx
    for mf in sorted(rdir.glob("*/manifest.json")):
        try:
            d = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        for it in (d.get("items") or []):
            if not isinstance(it, dict):
                continue
            meta = {
                "url": it.get("original_url") or it.get("aihot_url") or it.get("page_url") or "",
                "source": it.get("source_name") or it.get("provider") or "",
                "batch": mf.parent.name,
            }
            for k in ("images", "videos", "screenshots"):
                for x in (it.get(k) or []):
                    p = x.get("path") if isinstance(x, dict) else x
                    if not p:
                        continue
                    idx[str(p).replace("\\", "/").lstrip("./")] = meta
    return idx


def _find_research(idx, raw):
    p = str(raw or "").replace("\\", "/").lstrip("./")
    if p in idx:
        return idx[p]
    for k, v in idx.items():
        if p.endswith(k) or k.endswith(p):
            return v
    return None


def _resolve_media(wd, raw):
    p = Path(str(raw))
    if wd is not None and not p.is_absolute():
        p = wd / p
    return p


def _validate_media(sid, sc, wd, errors, warnings, avatar_path=None):
    """version 3 的素材契约：每场必须有真实媒体层；文件必须存在。"""
    media = sc.get("media")
    if media is None:
        # 兼容旧写法：content.image / assets 单图视为 background 媒体
        content = sc.get("content") or {}
        img = content.get("image") or content.get("image_path")
        if not img:
            assets = sc.get("assets") or content.get("assets") or content.get("images")
            if isinstance(assets, list) and assets:
                a0 = assets[0]
                img = a0.get("path") if isinstance(a0, dict) else str(a0)
            elif isinstance(assets, str):
                img = assets
        if img:
            media = [{"type": "image", "path": img, "role": "background"}]
            warnings.append("场景 %s 用旧写法提供素材（content.image/assets）；建议改为 version 3 的 media[] 并声明 type/role/motion" % sid)
    if not isinstance(media, list) or not media:
        if sc.get("type") == "presenter" and avatar_path and Path(avatar_path).is_file():
            return []
        errors.append("场景 %s 缺少 media[]（version 3 每场必须有真实图片/视频/截图/视频帧素材，禁止纯文字/纯色底画面）" % sid)
        return []
    out = []
    for i, m in enumerate(media):
        if not isinstance(m, dict):
            errors.append("场景 %s media[%d] 必须是对象 {type,path,role}" % (sid, i))
            continue
        mt = m.get("type") or ("image" if str(m.get("path", "")).lower().endswith((".png", ".jpg", ".jpeg", ".webp")) else "")
        if mt == "gif":
            warnings.append("场景 %s media[%d] 为 gif；fframes 不支持直接播放，需转视频或抽帧使用" % (sid, i))
        if mt not in MEDIA_TYPES:
            errors.append("场景 %s media[%d].type 未知：%s（允许 %s）" % (sid, i, mt, "/".join(MEDIA_TYPES)))
        role = m.get("role") or "background"
        if role not in MEDIA_ROLES:
            errors.append("场景 %s media[%d].role 未知：%s（允许 %s）" % (sid, i, role, "/".join(MEDIA_ROLES)))
        raw = m.get("path")
        if not raw:
            errors.append("场景 %s media[%d] 缺 path" % (sid, i))
            continue
        mp = _resolve_media(wd, raw)
        if wd is not None and not mp.is_file():
            errors.append("场景 %s 的素材文件不存在：%s" % (sid, raw))
        rect = m.get("rect")
        if rect is not None:
            if not (isinstance(rect, list) and len(rect) == 4 and all(isinstance(v, (int, float)) for v in rect)
                    and all(0.0 <= float(v) <= 1.0 for v in rect)):
                errors.append("场景 %s media[%d].rect 必须是 0~1 的 [x,y,w,h]" % (sid, i))
        out.append({"type": mt, "path": raw, "role": role, "motion": m.get("motion"),
                    "id": m.get("id"), "kind": m.get("kind"), "rect": rect})
    return out


def _validate_beats(sid, sc, kit, errors, warnings):
    prims = kit.get("primitives") or {}
    beats = sc.get("beats")
    if beats is None:
        beats = sc.get("animation")
        if isinstance(beats, list) and beats:
            warnings.append("场景 %s 使用旧字段 animation；建议改为 version 3 的 beats[] 并声明 primitive/layer/ease/duration" % sid)
    if not isinstance(beats, list) or len(beats) < 2:
        errors.append("场景 %s 缺少 beats（version 3 每场至少 2 个运动节拍）" % sid)
        return []
    layers = []
    for j, b in enumerate(beats):
        if not isinstance(b, dict):
            errors.append("场景 %s beats[%d] 必须是对象" % (sid, j))
            continue
        trig = b.get("atKey") or b.get("trigger") or b.get("at")
        if not trig:
            errors.append("场景 %s beats[%d] 缺触发锚点（atKey/trigger/at）" % (sid, j))
        target = b.get("target") or b.get("element")
        if not target:
            errors.append("场景 %s beats[%d] 缺 target（作用的元素/图层）" % (sid, j))
        prim = b.get("primitive")
        layer = b.get("layer") or "overlay"
        if layer not in BEAT_LAYERS:
            errors.append("场景 %s beats[%d].layer 未知：%s（允许 %s）" % (sid, j, layer, "/".join(BEAT_LAYERS)))
        layers.append(layer)
        if not prim:
            errors.append("场景 %s beats[%d] 缺 primitive（引用 packs/motion-kit.json）" % (sid, j))
        elif prims and prim not in prims:
            errors.append("场景 %s beats[%d].primitive 未在 motion-kit 中定义：%s" % (sid, j, prim))
        else:
            kit_layer = (prims.get(prim) or {}).get("layer")
            if layer == "media" and kit_layer not in ("media", None):
                errors.append("场景 %s beats[%d] 原语 %s 属于 %s 层，不能用于 media 层" % (sid, j, prim, kit_layer))
            if layer == "ground" and not any(x in str(b.get("desc") or b.get("action") or "") for x in ("trigger", "单次")):
                warnings.append("场景 %s beats[%d] 使用 ground 层：ground 只做被触发/有限时长的底层运动，禁止常驻扫描条/漂移" % (sid, j))
        ease = b.get("ease")
        if ease and kit.get("eases") and ease not in kit["eases"]:
            errors.append("场景 %s beats[%d].ease 未知：%s（允许 %s）" % (sid, j, ease, "/".join(kit["eases"])))
        dur = b.get("duration")
        if dur is not None:
            try:
                dv = float(dur)
                if dv < 0.05 or dv > 8.0:
                    errors.append("场景 %s beats[%d].duration 超出范围 0.05~8.0：%s" % (sid, j, dur))
            except (TypeError, ValueError):
                errors.append("场景 %s beats[%d].duration 必须是数字（秒）" % (sid, j))
        blob = "%s %s %s %s" % (b.get("element") or "", b.get("action") or "", b.get("target") or "", b.get("desc") or "")
        low = blob.lower()
        if any(w in blob for w in FORBIDDEN_DECOR) or any(w in low for w in FORBIDDEN_DECOR_EN):
            if "禁止" not in blob:
                errors.append("场景 %s beats[%d] 使用了禁止的持续装饰动画：%s" % (sid, j, blob[:80]))
    if sc.get("type") != "presenter":
        if "media" not in layers:
            errors.append("场景 %s 缺少 layer=media 的素材运动节拍（静图用 kenburns/pan/punch-in，视频保留原生或叠加）" % sid)
        if not any(l in ("main", "overlay", "follow") for l in layers):
            errors.append("场景 %s 缺少 layer=main/overlay/follow 的叙事节拍（标题/数字/标签/标记）" % sid)
    return layers



def load_storyboard(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate(data, engine_id=None, copy_path=None, workdir=None):
    """返回 (errors, warnings)。"""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["storyboard 必须是 JSON 对象"], []
    if data.get("version") not in (1, 2, 3):
        errors.append("version 必须为 1、2 或 3")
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
    version = data.get("version", 1)
    kit = load_motion_kit() if version >= 3 else {}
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
        avatar_path = (wd / "avatar" / "final_avatar.mp4") if wd is not None else None
        media_list = None
        if version >= 3:
            media_list = _validate_media(sid, sc, wd, errors, warnings, avatar_path=avatar_path)
            _validate_beats(sid, sc, kit, errors, warnings)
            # v3 素材重复检查取 media[].path 的第一张
            img = media_list[0]["path"] if media_list else None
        else:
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
        if version == 2:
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
    if version >= 3 and engine_id:
        caps_path = SKILL_ROOT / "engines" / engine_id / "capabilities.json"
        if caps_path.is_file():
            try:
                caps = json.loads(caps_path.read_text(encoding="utf-8"))
                pmap = caps.get("primitives") or {}
                for sc in scenes:
                    for j, b in enumerate(sc.get("beats") or []):
                        if not isinstance(b, dict):
                            continue
                        prim = b.get("primitive")
                        if not prim:
                            continue
                        cap = pmap.get(prim)
                        if not cap:
                            warnings.append("场景 %s beats[%d] 原语 %s 未在引擎 %s 能力表中声明，按未验证处理" % (sc.get("id"), j, prim, engine_id))
                        elif cap.get("support") == "unsupported":
                            fb = cap.get("fallback") or "预渲染透明片段作为视频层"
                            errors.append("场景 %s beats[%d] 原语 %s 不被引擎 %s 原生支持；请改用 %s 或换引擎" % (
                                sc.get("id"), j, prim, engine_id, fb))
                        elif cap.get("support") == "partial":
                            warnings.append("场景 %s beats[%d] 原语 %s 在 %s 中为部分支持：%s" % (
                                sc.get("id"), j, prim, engine_id, cap.get("impl", "")))
            except Exception as exc:
                warnings.append("读取引擎能力表失败：%s" % exc)
    # collected_* 素材必须来自 assets/research/ 且已在批次 manifest.json 登记并带来源
    if version >= 3 and wd is not None:
        research = _research_index(wd)
        for sc in scenes:
            for m in (sc.get("media") or []):
                if not isinstance(m, dict):
                    continue
                kind = str(m.get("kind") or "")
                if not kind.startswith("collected_"):
                    continue
                raw = str(m.get("path") or "").replace("\\", "/")
                if not raw.startswith("assets/research/"):
                    errors.append("场景 %s 的 %s 素材必须放在 assets/research/ 下：%s" % (sc.get("id"), kind, raw))
                    continue
                if not research:
                    errors.append("场景 %s 使用 %s 素材，但缺少 assets/research/*/manifest.json（先按 kivi-material 采集并归档）" % (sc.get("id"), kind))
                    continue
                meta = _find_research(research, raw)
                if not meta:
                    errors.append("场景 %s 的 %s 素材未在 assets/research/*/manifest.json 登记：%s" % (sc.get("id"), kind, raw))
                elif not meta.get("url") and not meta.get("source"):
                    errors.append("场景 %s 的 %s 素材缺来源（original_url/source_name）：%s" % (sc.get("id"), kind, raw))
    # 模板 asset_manifest：必填素材必须落进 storyboard media[].kind，贴纸必须有叠加层与弹出节拍
    if version >= 3 and wd is not None:
        st_path = wd / "design" / "style-template.json"
        if st_path.is_file():
            try:
                st = json.loads(st_path.read_text(encoding="utf-8"))
            except Exception:
                st = {}
            manifest = st.get("asset_manifest") or []
            kinds = set()
            sticker_layers = 0
            for sc in scenes:
                for m in (sc.get("media") or []):
                    if isinstance(m, dict):
                        if m.get("kind"):
                            kinds.add(m.get("kind"))
                        if m.get("role") == "sticker":
                            sticker_layers += 1
                if sc.get("type") == "presenter":
                    kinds.add("brand_presenter")
            for item in manifest:
                if not isinstance(item, dict) or item.get("required") is False:
                    continue
                kind = item.get("kind")
                if kind and kind not in kinds:
                    errors.append("模板 asset_manifest 必填项未在 storyboard media[].kind 落地：%s（kind=%s）" % (
                        item.get("id") or kind, kind))
                if kind == "generated_sticker" and sticker_layers == 0:
                    errors.append("模板要求生成贴纸（generated_sticker），但 storyboard 没有 role=sticker 的叠加素材层")
            if manifest:
                sticker_beat = False
                for sc in scenes:
                    for b in (sc.get("beats") or []):
                        if not isinstance(b, dict):
                            continue
                        blob = "%s %s" % (b.get("target") or "", b.get("desc") or "")
                        if b.get("primitive") in ("sticker-pop", "pop", "pulse") and any(
                                k in blob.lower() for k in ("sticker", "贴纸")):
                            sticker_beat = True
                has_sticker_req = any(isinstance(x, dict) and x.get("kind") == "generated_sticker"
                                      and x.get("required") is not False for x in manifest)
                if has_sticker_req and not sticker_beat:
                    errors.append("模板要求贴纸动画，但 storyboard 没有 target 指向贴纸的 overlay 弹出节拍（sticker-pop/pop/pulse）")
    # 字幕高亮词必须能在文案中找到
    if copy_norm:
        for term in ((data.get("captions") or {}).get("highlight") or []):
            if term and normalize_text(term) not in copy_norm:
                errors.append("captions.highlight 不在 copy.txt 中：%s" % term)
    return errors, warnings
