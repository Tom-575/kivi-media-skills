"""风格模板库：索引、查看、选用、校验与参考片证据采集。

  python scripts/style/style.py list [--type <type-id>] [--author <author-id>]
  python scripts/style/style.py show <template-id>
  python scripts/style/style.py apply <template-id> --workdir <wd> [--brand <系列>]
  python scripts/style/style.py verify --workdir <wd>
  python scripts/style/style.py validate
  python scripts/style/style.py index
  python scripts/style/style.py analyze <url|video> --out <dir> [--sheets N] [--cuts-threshold 0.3]
  python scripts/style/style.py extract --analysis <dir> --type <type-id> --author <author-id>
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import now_iso, read_json, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = SKILL_ROOT / "templates"
INDEX = TEMPLATES / "index.json"
STYLE_KEYS = ["narrative", "rhythm", "layout", "color", "typography", "motion", "sound", "assets"]
BRAND_KEYS = ["logo", "watermark", "end_card", "host", "tokens"]
CONF_LEVELS = ("high", "medium", "low")
DIMS3 = ["narrative", "material_strategy", "motion_grammar", "editing_rhythm", "composition",
         "typography_captions", "color_atmosphere", "sound_design", "brand_slots", "evidence"]
S3_STR_FIELDS = {
    "narrative": ["structure", "hook", "item_pattern", "ending", "presence"],
    "material_strategy": ["moving_ratio", "static_to_motion", "material_to_voice", "crop_mode"],
    "motion_grammar": ["camera", "text_motion", "graphic_motion", "transitions", "sync", "density", "signature_move"],
    "editing_rhythm": ["item_length", "voice_pace"],
    "composition": ["skeleton", "fixed_vs_variable"],
    "typography_captions": ["subtitle_style", "title_style", "keyword_highlight", "font_feel"],
    "visual_grammar": ["style_kind", "motif"],
    "text_rules": ["max_chars_per_screen", "number_check", "note"],
    "generation_policy": ["limits"],
    "color_atmosphere": ["roles", "mood", "texture"],
    "sound_design": ["voice", "bgm", "sfx_triggers", "silence"],
}
SUBTITLE_LIMIT_KEYS = ["lines", "max_chars_per_line", "relative_height"]
SHEET_COLS = 4
SHEET_ROWS = 4


def template_files():
    files = [p for p in TEMPLATES.glob("*/*/v*.json") if p.is_file() and p.relative_to(TEMPLATES).parts[0] not in ("covers", "drafts")]
    return sorted(files)


def load_template(path):
    return read_json(path, {}) or {}


def _version_num(version):
    m = re.match(r"v(\d+)$", version or "")
    return int(m.group(1)) if m else -1


def load_all():
    out = []
    for p in template_files():
        t = load_template(p)
        t["_path"] = str(p)
        t["_version"] = p.stem
        t["version"] = t.get("version") or p.stem
        out.append(t)
    return out


def find_template(tid):
    """tid 可写 <type>/<author>（取最新版本）或 <type>/<author>@v0（指定版本）。"""
    base, _, ver = tid.partition("@")
    matches = [t for t in load_all() if t.get("id") == base]
    if ver:
        matches = [t for t in matches if t["_version"] == ver]
    if not matches:
        return None
    matches.sort(key=lambda t: _version_num(t["_version"]))
    return matches[-1]


def _non_empty_str(v):
    return isinstance(v, str) and bool(v.strip())


def _non_empty_list(v):
    return isinstance(v, list) and len(v) > 0


def _brand_literals():
    """从品牌包动态收集品牌名/id，用于拦截模板里写死品牌字面量（不在代码里写死任何品牌名）。"""
    root = Path(os.environ.get("KIVI_WORKSPACE") or (Path.home() / ".kivi-media")) / "brands"
    names = set()
    if root.is_dir():
        for bj in root.glob("*/brand.json"):
            d = read_json(bj, {}) or {}
            for k in ("name", "id"):
                v = (d.get(k) or "").strip()
                if len(v) >= 2:
                    names.add(v)
    return sorted(names)


def validate_asset_manifest(t):
    """校验 asset_manifest：模板必须把签名素材（贴纸/信息图/短剧等）写成可执行清单。"""
    errs = []
    manifest = t.get("asset_manifest")
    if manifest is None:
        return errs
    if not isinstance(manifest, list):
        return ["asset_manifest 必须是数组"]
    seen = set()
    for i, item in enumerate(manifest):
        if not isinstance(item, dict):
            errs.append("asset_manifest[%d] 必须是对象" % i)
            continue
        aid = item.get("id")
        if not _non_empty_str(aid):
            errs.append("asset_manifest[%d] 缺 id" % i)
        elif aid in seen:
            errs.append("asset_manifest id 重复：%s" % aid)
        seen.add(aid)
        kind = item.get("kind")
        if not _non_empty_str(kind):
            errs.append("asset_manifest[%d] 缺 kind" % i)
        spec = item.get("spec")
        if not _non_empty_str(spec):
            errs.append("asset_manifest[%d] 缺 spec（生成/采集规格）" % i)
        elif str(kind or "").startswith("collected_") and not any(
                k in str(spec) for k in ("来源", "出处", "署名", "链接", "标注")):
            errs.append("asset_manifest[%d] 为 %s，spec 必须写明来源链/署名/出处标注要求" % (i, kind))
        if "required" in item and not isinstance(item.get("required"), bool):
            errs.append("asset_manifest[%d].required 必须是 true/false" % i)
    return errs


COLLECTED_KINDS = ("collected_screenshot", "collected_image", "collected_video")
GENERATED_WORDS = ("生成", "生图", "comfyui", "local image", "模型", "zimage", "gpt-image")
GEN_LIMIT_WORDS = ("%", "占比", "不超过", "仅作", "仅用", "仅用于", "只用于", "兜底", "不替代", "上限")


def _is_real_material_dominant(ratio):
    """根据 material_strategy.evidence_ratio 判断参考片是否以真实素材（实拍/截图/图表/录屏）为主。"""
    s = str(ratio or "")
    if not s:
        return False
    if any(k in s for k in ("真实素材为主", "实拍为主", "截图为主", "录屏为主", "新闻画面为主", "真实证据为主")):
        return True
    for m in re.finditer(r"(实拍|截图|录屏|新闻画面|历史影像|图表|证据)[^%\d]{0,16}(\d{1,3})\s*%", s):
        if int(m.group(2)) >= 40:
            return True
    for k in ("实拍", "截图", "录屏", "新闻画面", "历史影像", "证据"):
        idx = s.find(k)
        if idx >= 0 and any(w in s[idx:idx + 12] for w in ("为主", "主体", "主导")):
            return True
    return False


def validate_real_material_policy(t, ratio):
    """真实素材为主的模板：必须要求 collected_*、真实来源排第一、生成占比有上限。"""
    errs = []
    if not _is_real_material_dominant(ratio):
        return errs
    manifest = t.get("asset_manifest") or []
    required_collected = [x for x in manifest if isinstance(x, dict)
                          and x.get("kind") in COLLECTED_KINDS and x.get("required") is True]
    if not required_collected:
        errs.append("参考片真实素材为主（evidence_ratio=%s），asset_manifest 必须包含 required=true 的 collected_screenshot / collected_image / collected_video（生成素材只能兜底）" % ratio)
    sources = ((t.get("material_brief") or {}).get("sources") or [])
    first = str(sources[0]) if sources else ""
    if first and any(w in first.lower() for w in GENERATED_WORDS):
        errs.append("真实素材为主的模板 material_brief.sources[0] 不能是生成服务（当前：%s）；真实来源（原始出处/官网/官方社媒/同主题报道/公开数据）必须排前" % first)
    gp = t.get("generation_policy") or {}
    allowed = gp.get("allowed") or []
    uses_generated = any(any(w in str(x).lower() for w in ("生成", "generated", "生图")) for x in allowed)
    if uses_generated:
        limits = str(gp.get("limits") or "")
        if not any(w in limits for w in GEN_LIMIT_WORDS):
            errs.append("真实素材为主的模板允许生成素材时，generation_policy.limits 必须写明占比上限或「仅作兜底」（当前：%s）" % (limits or "空"))
    return errs


ELEMENT_KINDS = ("text", "title", "caption", "image", "video", "sticker", "infographic", "shape", "logo",
                 "watermark", "end_card", "presenter", "chart", "icon")
CUE_TYPES = ("voice", "bgm", "sfx", "silence", "duck")
TRANSITION_TYPES = ("cut", "fade", "dissolve", "slide", "wipe", "zoom", "push", "whip", "flash", "none")


def validate_runtime_fields(t):
    """校验模板可执行运行时字段（均可选，写了就必须可执行）：style_tokens / elements / transitions /
    audio_cues / runtime。"""
    errs = []
    tokens = t.get("style_tokens")
    if tokens is not None:
        if not isinstance(tokens, dict) or not tokens:
            errs.append("style_tokens 必须是非空对象（命名 token → 值，值可写 {{brand.tokens.*}} 变量）")
        else:
            for k, v in tokens.items():
                if not isinstance(k, str) or not k.strip():
                    errs.append("style_tokens 键必须是非空字符串")
                if not isinstance(v, (str, int, float)):
                    errs.append("style_tokens.%s 必须是字符串或数字（颜色/字号/比例/时长）" % k)
    elements = t.get("elements")
    if elements is not None:
        if not isinstance(elements, list) or not elements:
            errs.append("elements 必须是非空数组")
        else:
            seen = set()
            for i, el in enumerate(elements):
                if not isinstance(el, dict):
                    errs.append("elements[%d] 必须是对象" % i)
                    continue
                eid = el.get("id")
                if not _non_empty_str(eid):
                    errs.append("elements[%d] 缺 id" % i)
                elif eid in seen:
                    errs.append("elements id 重复：%s" % eid)
                seen.add(eid)
                kind = el.get("kind")
                if kind not in ELEMENT_KINDS:
                    errs.append("elements[%d].kind 未知：%s（允许 %s）" % (i, kind, "/".join(ELEMENT_KINDS)))
                if not any(_non_empty_str(el.get(k)) or isinstance(el.get(k), (dict, list)) for k in ("content", "text", "source", "motion")):
                    errs.append("elements[%d] 缺 content/text/source/motion（元素必须说明放什么或怎么动）" % i)
    transitions = t.get("transitions")
    if transitions is not None:
        if not isinstance(transitions, list) or not transitions:
            errs.append("transitions 必须是非空数组")
        else:
            for i, tr in enumerate(transitions):
                if isinstance(tr, str):
                    if tr not in TRANSITION_TYPES:
                        errs.append("transitions[%d] 未知类型：%s（允许 %s）" % (i, tr, "/".join(TRANSITION_TYPES)))
                    continue
                if not isinstance(tr, dict) or tr.get("type") not in TRANSITION_TYPES:
                    errs.append("transitions[%d] 缺 type 或类型未知（允许 %s）" % (i, "/".join(TRANSITION_TYPES)))
                dur = tr.get("duration_s") if isinstance(tr, dict) else None
                if dur is not None and not (isinstance(dur, (int, float)) and 0 <= dur <= 2.0):
                    errs.append("transitions[%d].duration_s 必须在 0~2.0 秒" % i)
    cues = t.get("audio_cues")
    if cues is not None:
        if not isinstance(cues, list) or not cues:
            errs.append("audio_cues 必须是非空数组")
        else:
            for i, c in enumerate(cues):
                if not isinstance(c, dict):
                    errs.append("audio_cues[%d] 必须是对象" % i)
                    continue
                if c.get("type") not in CUE_TYPES:
                    errs.append("audio_cues[%d].type 未知：%s（允许 %s）" % (i, c.get("type"), "/".join(CUE_TYPES)))
                if not (_non_empty_str(c.get("trigger")) or _non_empty_str(c.get("at"))):
                    errs.append("audio_cues[%d] 缺 trigger 或 at（音频触发点）" % i)
    runtime = t.get("runtime")
    if runtime is not None:
        if not isinstance(runtime, dict) or not runtime:
            errs.append("runtime 必须是非空对象")
        else:
            for k in ("fps", "aspect", "duration_s", "engine", "scene_template", "variables"):
                if k in runtime and runtime[k] in (None, "", [], {}):
                    errs.append("runtime.%s 不能为空" % k)
            fps = runtime.get("fps")
            if fps is not None and not (isinstance(fps, (int, float)) and 12 <= fps <= 120):
                errs.append("runtime.fps 必须在 12~120")
            dur = runtime.get("duration_s")
            if dur is not None and not (isinstance(dur, (int, float)) and 1 <= dur <= 1800):
                errs.append("runtime.duration_s 必须在 1~1800 秒")
            stpl = runtime.get("scene_template")
            if stpl is not None:
                if not _non_empty_str(stpl):
                    errs.append("runtime.scene_template 必须是非空字符串")
                elif not (SKILL_ROOT / stpl).exists():
                    errs.append("runtime.scene_template 路径不存在：%s" % stpl)
    return errs


def validate_template(t, strict=False):
    errs = []
    tid = t.get("id", "")
    schema = t.get("schema")
    if schema not in (1, 2, 3):
        errs.append("schema 必须是 1、2 或 3")
    if not tid or "/" not in tid:
        errs.append("id 必须是 <type-id>/<author-id>")
    typ = t.get("type") or {}
    aut = t.get("author") or {}
    if not typ.get("id") or not typ.get("name"):
        errs.append("缺 type.id 或 type.name")
    if not aut.get("id") or not aut.get("name"):
        errs.append("缺 author.id 或 author.name")
    if tid and typ.get("id") and aut.get("id") and tid != "%s/%s" % (typ.get("id"), aut.get("id")):
        errs.append("id 与 type/author 不一致")
    for k in ("summary", "description"):
        if not str(t.get(k, "")).strip():
            errs.append("缺 %s" % k)
    list_keys = ["tags", "fit_scenarios", "replicate", "do_not_copy"]
    if schema in (2, 3):
        list_keys.append("variable")
    for k in list_keys:
        if not _non_empty_list(t.get(k)):
            errs.append("%s 必须是非空数组" % k)
    if len(t.get("do_not_copy") or []) < 3:
        errs.append("do_not_copy 至少 3 条")

    analysis = t.get("analysis") or {}
    if not _non_empty_list(analysis.get("basis")):
        errs.append("缺 analysis.basis（分析依据）")

    if schema == 3:
        for k in DIMS3:
            if (analysis.get("confidence_by_dim") or {}).get(k) not in CONF_LEVELS:
                errs.append("analysis.confidence_by_dim.%s 必须是 high / medium / low" % k)
        if not isinstance(analysis.get("gaps"), list):
            errs.append("analysis.gaps 必须是数组（没有缺口写空数组）")
        for sec, fields in S3_STR_FIELDS.items():
            obj = t.get(sec) or {}
            for f in fields:
                if not _non_empty_str(obj.get(f)):
                    errs.append("缺 %s.%s" % (sec, f))
        tc = t.get("typography_captions") or {}
        limits = tc.get("subtitle_limits") or {}
        if not isinstance(limits, dict):
            errs.append("typography_captions.subtitle_limits 必须是对象")
        else:
            for f in SUBTITLE_LIMIT_KEYS:
                if not _non_empty_str(limits.get(f)):
                    errs.append("缺 typography_captions.subtitle_limits.%s" % f)
        vg = t.get("visual_grammar") or {}
        if not _non_empty_list(vg.get("forbidden")):
            errs.append("visual_grammar.forbidden 必须是非空数组（无禁忌写 [\"无\"]）")
        gp = t.get("generation_policy") or {}
        if not _non_empty_list(gp.get("allowed")):
            errs.append("generation_policy.allowed 必须是非空数组（不生成素材写 [\"不生成素材\"]）")
        mb = t.get("material_brief") or {}
        if not isinstance(mb, dict) or not _non_empty_list(mb.get("sources")):
            errs.append("material_brief.sources 必须是非空数组（素材来源优先级）")
        else:
            for kind in ("image", "video", "screenshot", "text", "article", "website"):
                obj = mb.get(kind)
                if not isinstance(obj, dict) or not _non_empty_str(obj.get("standard")):
                    errs.append("缺 material_brief.%s.standard（不需要写「无」）" % kind)
        ms = t.get("material_strategy") or {}
        if not _non_empty_list(ms.get("types")):
            errs.append("material_strategy.types 必须是非空数组")
        er = t.get("editing_rhythm") or {}
        if not isinstance(er.get("measured"), dict) or not er.get("measured"):
            errs.append("缺 editing_rhythm.measured（实测节奏数字）")
        comp = t.get("composition") or {}
        if not _non_empty_list(comp.get("hierarchy")):
            errs.append("composition.hierarchy 必须是非空数组")
        zones = comp.get("zones")
        if not _non_empty_list(zones):
            errs.append("composition.zones 必须是非空数组")
        else:
            for i, z in enumerate(zones):
                if not isinstance(z, dict) or not all(_non_empty_str(z.get(f)) for f in ("role", "content", "relative_area", "behavior")):
                    errs.append("composition.zones[%d] 缺 role/content/relative_area/behavior" % i)
        bs = t.get("brand_slots") or {}
        if not _non_empty_str(bs.get("defaults")):
            errs.append("缺 brand_slots.defaults")
        if not isinstance(bs.get("overrides"), list):
            errs.append("brand_slots.overrides 必须是数组")
        for i, x in enumerate(t.get("replicate") or []):
            if not _non_empty_str(x):
                errs.append("replicate[%d] 为空" % i)
        src = t.get("source") or {}
        for k in ("url", "duration_s", "aspect", "resolution"):
            if k not in src:
                errs.append("缺 source.%s" % k)
        # v3 扩展字段：封面、叙事动画、特效与禁止项一致性
        cover = t.get("cover")
        if cover is not None:
            if not isinstance(cover, dict):
                errs.append("cover 必须是对象")
            else:
                if not isinstance(cover.get("required"), bool):
                    errs.append("cover.required 必须是 true/false")
                if cover.get("required"):
                    for f in ("description", "visual", "composition", "motion", "fallback"):
                        if not _non_empty_str(cover.get(f)):
                            errs.append("缺 cover.%s（封面必须有图片/视频主视觉与 0-1s 动效）" % f)
        na = t.get("narrative_animation")
        if na is not None:
            if not isinstance(na, dict):
                errs.append("narrative_animation 必须是对象")
            else:
                for f in ("role", "layer_stack", "timing", "text_beats"):
                    if not na.get(f):
                        errs.append("缺 narrative_animation.%s" % f)
                beats = na.get("text_beats")
                if isinstance(beats, list):
                    if len(beats) < 2:
                        errs.append("narrative_animation.text_beats 至少 2 个节拍")
                    for i, b in enumerate(beats):
                        if not isinstance(b, dict) or not _non_empty_str(b.get("name")) or not _non_empty_str(b.get("motion")):
                            errs.append("narrative_animation.text_beats[%d] 缺 name/motion" % i)
        effs = t.get("effects")
        if effs is not None and not isinstance(effs, list):
            errs.append("effects 必须是数组")
        errs.extend(validate_asset_manifest(t))
        blob = json.dumps({k: v for k, v in t.items() if not str(k).startswith("_")}, ensure_ascii=False)
        for bad in _brand_literals():
            if bad in blob:
                errs.append("模板含硬编码品牌名「%s」：改为变量占位 {{brand.name}} / {{brand.channel}} / {{brand.logo}} / {{brand.chibi}} / {{brand.tokens}}" % bad)
        eh = t.get("engine_hint")
        if eh is not None and not _non_empty_str(eh):
            errs.append("engine_hint 必须是非空字符串（引擎 id，如 popost / garden-skills / fframes / remotion-sticker）")
        st = t.get("scene_template")
        if st is not None:
            if not _non_empty_str(st):
                errs.append("scene_template 必须是非空字符串（可复用场景骨架路径）")
            elif not (SKILL_ROOT / st).exists():
                errs.append("scene_template 路径不存在：%s" % st)
        errs.extend(validate_runtime_fields(t))
        if strict:
            if not isinstance(na, dict) or not na:
                errs.append("最新版模板缺 narrative_animation（签名动画必须写成可执行节拍，不能只留在自然语言里）")
            if not isinstance(effs, list) or not effs:
                errs.append("最新版模板缺 effects（贴纸弹出/高亮/划线等特效必须显式声明）")
            if not _non_empty_str(eh):
                errs.append("最新版模板缺 engine_hint（必须写明推荐渲染引擎，避免默认套成别的风格）")
            ratio = str(ms.get("evidence_ratio") or "").strip()
            if not ratio:
                errs.append("最新版模板缺 material_strategy.evidence_ratio（写明参考片真实实拍/截图/图表/口播/生成的占比或角色）")
            else:
                errs.extend(validate_real_material_policy(t, ratio))
        return errs

    style = t.get("style") or {}
    for k in STYLE_KEYS:
        if not str(style.get(k, "")).strip():
            errs.append("缺 style.%s" % k)

    if analysis.get("confidence") not in CONF_LEVELS:
        errs.append("analysis.confidence 必须是 high / medium / low")

    if schema == 2:
        cbd = analysis.get("confidence_by_dim") or {}
        for k in STYLE_KEYS:
            if cbd.get(k) not in CONF_LEVELS:
                errs.append("analysis.confidence_by_dim.%s 必须是 high / medium / low" % k)
        if not isinstance(analysis.get("gaps"), list):
            errs.append("analysis.gaps 必须是数组（没有缺口写空数组）")

        layout = t.get("layout_spec") or {}
        if not _non_empty_str(layout.get("canvas")):
            errs.append("缺 layout_spec.canvas")
        zones = layout.get("zones")
        if not _non_empty_list(zones):
            errs.append("layout_spec.zones 必须是非空数组")
        else:
            for i, z in enumerate(zones):
                if not isinstance(z, dict) or not _non_empty_str(z.get("name")) or not _non_empty_str(z.get("content")):
                    errs.append("layout_spec.zones[%d] 缺 name 或 content" % i)
        for k in ("hierarchy", "rules"):
            if not _non_empty_list(layout.get(k)):
                errs.append("layout_spec.%s 必须是非空数组" % k)

        rhythm = t.get("rhythm_spec") or {}
        measured = rhythm.get("measured")
        if not isinstance(measured, dict) or not measured:
            errs.append("缺 rhythm_spec.measured（实测节奏数字）")
        for k in ("structure", "transitions"):
            if not _non_empty_str(rhythm.get(k)):
                errs.append("缺 rhythm_spec.%s" % k)

    brand = t.get("brand_injection") or {}
    if brand.get("required") is not True:
        errs.append("brand_injection.required 必须为 true")
    for k in BRAND_KEYS:
        if not str(brand.get(k, "")).strip():
            errs.append("缺 brand_injection.%s" % k)
    src = t.get("source") or {}
    for k in ("url", "duration_s", "aspect", "resolution"):
        if k not in src:
            errs.append("缺 source.%s" % k)
    return errs


def cmd_validate(_args):
    all_t = load_all()
    if not all_t:
        _cli.fail(_cli.ERROR, "模板库为空：%s" % TEMPLATES)
    latest = {}
    for t in all_t:
        key = t.get("id") or t["_path"]
        if key not in latest or _version_num(t["_version"]) > _version_num(latest[key]["_version"]):
            latest[key] = t
    latest_paths = {t["_path"] for t in latest.values()}
    failed = []
    for t in all_t:
        errs = validate_template(t, strict=(t["_path"] in latest_paths) and not t.get("draft"))
        if errs:
            failed.append((t.get("id") or t["_path"], errs))
    if failed:
        for tid, errs in failed:
            print("✗ %s" % tid, file=sys.stderr)
            for e in errs:
                print("  - %s" % e, file=sys.stderr)
        _cli.fail(_cli.ERROR, "模板校验未通过：%d 个" % len(failed))
    print("模板校验通过：%d 个" % len(all_t))
    _cli.report(valid=True, count=len(all_t))


def build_index():
    types = {}
    latest = {}
    for t in load_all():
        key = t["id"]
        if key not in latest or _version_num(t["_version"]) > _version_num(latest[key]):
            latest[key] = t["_version"]
    for t in load_all():
        tid = t["type"]["id"]
        aid = t["author"]["id"]
        types.setdefault(tid, {"id": tid, "name": t["type"]["name"], "authors": {}})
        types[tid]["authors"].setdefault(aid, {"id": aid, "name": t["author"]["name"], "templates": []})
        types[tid]["authors"][aid]["templates"].append({
            "id": t["id"],
            "version": t["_version"],
            "latest": t["_version"] == latest[t["id"]],
            "summary": t.get("summary", ""),
            "aspect": (t.get("source") or {}).get("aspect"),
            "duration_s": (t.get("source") or {}).get("duration_s"),
            "tags": t.get("tags", []),
            "motion": (t.get("motion_grammar") or {}).get("signature_move") or (t.get("style") or {}).get("motion", ""),
            "schema": t.get("schema"),
            "path": str(Path(t["_path"]).relative_to(SKILL_ROOT)),
        })
    out = {"schema": 3, "updated_at": now_iso(), "types": []}
    for tid in sorted(types):
        typ = types[tid]
        authors = []
        for a in sorted(typ["authors"]):
            aut = typ["authors"][a]
            aut["templates"].sort(key=lambda x: _version_num(x["version"]), reverse=True)
            authors.append(aut)
        out["types"].append({"id": typ["id"], "name": typ["name"], "authors": authors})
    return out


def cmd_index(_args):
    idx = build_index()
    write_json(INDEX, idx)
    n = sum(len(a["templates"]) for t in idx["types"] for a in t["authors"])
    print("索引已更新：%d 个类型，%d 个模板" % (len(idx["types"]), n))
    _cli.report(types=len(idx["types"]), templates=n)


def cmd_list(args):
    idx = read_json(INDEX, {}) or build_index()
    rows = 0
    for typ in idx.get("types", []):
        if args.type and typ["id"] != args.type:
            continue
        print("\n[类型] %s (%s)" % (typ["name"], typ["id"]))
        for aut in typ.get("authors", []):
            if args.author and aut["id"] != args.author:
                continue
            print("  [作者] %s (%s)" % (aut["name"], aut["id"]))
            groups = {}
            for t in aut.get("templates", []):
                groups.setdefault(t["id"], []).append(t)
            for tid, items in groups.items():
                items.sort(key=lambda x: _version_num(x.get("version")), reverse=True)
                latest = items[0]
                rows += 1
                vers = " / ".join(x.get("version", "v0") for x in items)
                print("    - %s | 最新 %s | %s | %ss | %s" % (
                    tid, latest.get("version"), latest.get("aspect"), latest.get("duration_s"), latest.get("summary")))
                if len(items) > 1:
                    print("      版本：%s（同一参考片的不同提炼版本，不是不同风格）" % vers)
                if latest.get("motion"):
                    print("      靠什么动：%s" % latest.get("motion"))
    if not rows:
        print("没有匹配的模板")
    _cli.report(count=rows)


def cmd_show(args):
    t = find_template(args.id)
    if not t:
        _cli.fail(_cli.USAGE, "找不到模板：%s（python scripts/style/style.py list）" % args.id)
    print("%s@%s" % (t["id"], t["_version"]))
    print("类型：%s (%s)" % (t["type"]["name"], t["type"]["id"]))
    print("作者：%s (%s)" % (t["author"]["name"], t["author"]["id"]))
    src = t.get("source") or {}
    print("来源：%s" % src.get("url", ""))
    print("规格：%s · %s · %ss · %s 章" % (src.get("aspect"), src.get("resolution"), src.get("duration_s"), src.get("chapters")))
    analysis = t.get("analysis") or {}
    print("\n一句话：%s" % t["summary"])
    print("\n一段话：%s" % t["description"])
    if t.get("schema") == 3:
        def show_obj(sec, title):
            obj = t.get(sec) or {}
            print("\n%s：" % title)
            for k, v in obj.items():
                if k == "zones":
                    for z in v or []:
                        print("  - %s｜%s｜%s｜%s" % (z.get("role"), z.get("relative_area"), z.get("content"), z.get("behavior")))
                elif isinstance(v, list):
                    print("  %s：%s" % (k, "；".join(str(x) for x in v)))
                elif isinstance(v, dict):
                    print("  %s：%s" % (k, json.dumps(v, ensure_ascii=False)))
                else:
                    print("  %s：%s" % (k, v))
        for sec, title in (("narrative", "叙事结构"), ("material_strategy", "素材策略"), ("motion_grammar", "运动语法"),
                           ("editing_rhythm", "节奏剪辑"), ("composition", "构图骨架"),
                           ("typography_captions", "文字字幕"), ("visual_grammar", "画法与禁忌"),
                           ("text_rules", "上屏文字规则"), ("generation_policy", "素材生成政策"),
                           ("material_brief", "素材采集标准"),
                           ("color_atmosphere", "色彩氛围"), ("sound_design", "声音设计"),
                           ("brand_slots", "品牌位"), ("narrative_animation", "叙事动画"),
                           ("effects", "特效"), ("asset_manifest", "素材资产清单"),
                           ("style_tokens", "样式 token"), ("elements", "元素清单"),
                           ("transitions", "转场"), ("audio_cues", "音频触发"),
                           ("runtime", "运行时"), ("shot_types", "镜头骨架"),
                           ("beat_sheet", "节拍表"), ("cover", "封面")):
            show_obj(sec, title)
        cbd = analysis.get("confidence_by_dim") or {}
        print("\n分析依据：%s" % "、".join(analysis.get("basis") or []))
        print("分项置信度：%s" % "，".join("%s=%s" % (k, cbd.get(k)) for k in DIMS3))
        if analysis.get("gaps"):
            print("证据缺口：")
            for g in analysis["gaps"]:
                print("  - %s" % g)
        print("\n复现要点：")
        for x in t.get("replicate") or []:
            print("  - %s" % x)
        print("\n可变项：")
        for x in t.get("variable") or []:
            print("  - %s" % x)
        print("\n禁止照抄：")
        for x in t.get("do_not_copy") or []:
            print("  - %s" % x)
        _cli.report(template=t["id"])
        return
    print("\n分析依据：%s；置信度：%s" % ("、".join(analysis.get("basis") or []), analysis.get("confidence")))
    cbd = analysis.get("confidence_by_dim") or {}
    if cbd:
        print("分项置信度：%s" % "，".join("%s=%s" % (k, cbd.get(k)) for k in STYLE_KEYS))
    if analysis.get("gaps"):
        print("证据缺口：")
        for g in analysis["gaps"]:
            print("  - %s" % g)
    print("\n风格拆解：")
    for k in STYLE_KEYS:
        print("  %s：%s" % (k, t["style"][k]))
    layout = t.get("layout_spec") or {}
    if layout:
        print("\n版式分区（%s）：" % layout.get("canvas", ""))
        for z in layout.get("zones") or []:
            print("  - %s｜%s｜%s" % (z.get("name"), z.get("region", ""), z.get("content", "")))
        print("视觉层级：")
        for x in layout.get("hierarchy") or []:
            print("  - %s" % x)
        print("版式规则：")
        for x in layout.get("rules") or []:
            print("  - %s" % x)
    rhythm = t.get("rhythm_spec") or {}
    if rhythm:
        print("\n节奏实测：%s" % json.dumps(rhythm.get("measured", {}), ensure_ascii=False))
        print("结构：%s" % rhythm.get("structure", ""))
        print("转场：%s" % rhythm.get("transitions", ""))
    print("\n复现要点：")
    for x in t["replicate"]:
        print("  - %s" % x)
    if t.get("variable"):
        print("\n可变项：")
        for x in t["variable"]:
            print("  - %s" % x)
    print("\n品牌注入（必须）：")
    for k in BRAND_KEYS:
        print("  %s：%s" % (k, t["brand_injection"][k]))
    print("\n禁止照抄：")
    for x in t["do_not_copy"]:
        print("  - %s" % x)
    _cli.report(template=t["id"])


def resolve_brand(wd, brand_arg):
    meta = read_json(wd / "meta.json", {}) or {}
    cands = []
    if brand_arg:
        p = Path(brand_arg).expanduser()
        cands += [p, wd / brand_arg, wd / "brand" / brand_arg, SKILL_ROOT / brand_arg]
    mb = meta.get("brand")
    if mb:
        p = Path(mb).expanduser()
        cands += [p, wd / mb, SKILL_ROOT / mb, wd / "brand" / Path(mb).name]
    for c in cands:
        if c.is_dir() and (c / "brand.json").is_file():
            return c.resolve()
    from core import project
    bd = project.resolve_brand(brand_arg or mb, wd)
    if bd and Path(bd).is_dir() and (Path(bd) / "brand.json").is_file():
        return Path(bd).resolve()
    return None


def brand_logos(brand_dir):
    names = ["logo_on_light.png", "logo_on_dark.png"]
    found = [n for n in names if (brand_dir / n).is_file()]
    if not found:
        found = sorted(p.name for p in brand_dir.glob("logo*.png") if p.is_file())
    return found


def cmd_apply(args):
    wd = Path(args.workdir).expanduser().resolve()
    if not (wd / "meta.json").is_file():
        _cli.fail(_cli.USAGE, "不是项目目录：%s（缺 meta.json）" % wd)
    t = find_template(args.id)
    if not t:
        _cli.fail(_cli.USAGE, "找不到模板：%s（python scripts/style/style.py list）" % args.id)
    brand_dir = resolve_brand(wd, args.brand)
    if not brand_dir:
        _cli.fail(_cli.NEED_USER, "找不到品牌包：先建品牌包（skills/kivi-brand）或用 --brand 指定目录")
    logos = brand_logos(brand_dir)
    if not logos:
        _cli.fail(_cli.NEED_USER, "品牌包缺 logo（logo_on_light.png / logo_on_dark.png）：%s" % brand_dir)
    theme = read_json(brand_dir / "theme.json", {}) or {}
    brand_json = read_json(brand_dir / "brand.json", {}) or {}
    if t.get("schema") == 3:
        brand_name = brand_json.get("name") or brand_dir.name
        brand_checklist = [
            "片头出现 {{brand.name}}（%s）logo，使用 %s" % (brand_name, ", ".join(logos)),
            "常驻品牌水印按 {{brand.watermark}} 注入，避开平台 UI 与字幕带",
            "片尾 2 秒品牌落版，含 {{brand.logo}} 与 {{brand.channel}}",
            "主色与强调色取自 theme.json：%s" % json.dumps(theme.get("tokens", {}), ensure_ascii=False),
            "禁止照抄项逐条核对：%s" % "；".join(t["do_not_copy"]),
        ]
        applied = {
            "schema": 3,
            "template_id": t["id"],
            "template_version": t["_version"],
            "type": t["type"],
            "author": t["author"],
            "summary": t["summary"],
            "description": t["description"],
            "narrative": t.get("narrative", {}),
            "material_strategy": t.get("material_strategy", {}),
            "motion_grammar": t.get("motion_grammar", {}),
            "narrative_animation": t.get("narrative_animation", {}),
            "effects": t.get("effects", []),
            "engine_hint": t.get("engine_hint"),
            "scene_template": t.get("scene_template"),
            "cover": t.get("cover"),
            "shot_types": t.get("shot_types", []),
            "beat_sheet": t.get("beat_sheet", []),
            "asset_manifest": t.get("asset_manifest", []),
            "motion_metrics": t.get("motion_metrics", {}),
            "media_policy": t.get("media_policy", {}),
            "editing_rhythm": t.get("editing_rhythm", {}),
            "composition": t.get("composition", {}),
            "typography_captions": t.get("typography_captions", {}),
            "visual_grammar": t.get("visual_grammar", {}),
            "text_rules": t.get("text_rules", {}),
            "generation_policy": t.get("generation_policy", {}),
            "material_brief": t.get("material_brief", {}),
            "color_atmosphere": t.get("color_atmosphere", {}),
            "sound_design": t.get("sound_design", {}),
            "brand_slots": t.get("brand_slots", {}),
            "style_tokens": t.get("style_tokens", {}),
            "elements": t.get("elements", []),
            "transitions": t.get("transitions", []),
            "audio_cues": t.get("audio_cues", []),
            "runtime": t.get("runtime", {}),
            "replicate": t["replicate"],
            "variable": t.get("variable", []),
            "do_not_copy": t["do_not_copy"],
            "analysis": t.get("analysis", {}),
            "applied_at": now_iso(),
            "brand": {
                "dir": str(brand_dir),
                "id": brand_json.get("id") or brand_dir.name,
                "name": brand_json.get("name") or brand_dir.name,
                "channel": brand_json.get("channel") or brand_json.get("name") or brand_dir.name,
                "logo_files": logos,
                "tokens": theme.get("tokens", {}),
                "fonts": theme.get("fonts", {}),
                "layout": theme.get("layout", {}),
                "watermark": theme.get("watermark", {}),
                "presenter": "presenter.png" if (brand_dir / "presenter.png").is_file() else "",
                "chibi": sorted(p.name for p in (brand_dir / "chibi").glob("*.png")) if (brand_dir / "chibi").is_dir() else [],
                "voice": read_json(brand_dir / "voice.json", {}) or {},
                "variables": {
                    "brand.name": brand_json.get("name") or brand_dir.name,
                    "brand.channel": brand_json.get("channel") or brand_json.get("name") or brand_dir.name,
                    "brand.logo": logos[0] if logos else "",
                    "brand.logo_files": logos,
                    "brand.watermark": theme.get("watermark", {}),
                    "brand.tokens": theme.get("tokens", {}),
                    "brand.fonts": theme.get("fonts", {}),
                    "brand.presenter": "presenter.png" if (brand_dir / "presenter.png").is_file() else "",
                    "brand.chibi": sorted(p.name for p in (brand_dir / "chibi").glob("*.png")) if (brand_dir / "chibi").is_dir() else [],
                    "brand.voice": read_json(brand_dir / "voice.json", {}) or {},
                },
            },
            "brand_checklist": brand_checklist,
        }
        from core import variables
        applied["variables"] = variables.build_context(wd, brand_dir)
    else:
        applied = {
            "schema": 2,
            "template_id": t["id"],
            "template_version": t["_version"],
            "type": t["type"],
            "author": t["author"],
            "summary": t["summary"],
            "description": t["description"],
            "style": t["style"],
            "layout_spec": t.get("layout_spec", {}),
            "rhythm_spec": t.get("rhythm_spec", {}),
            "replicate": t["replicate"],
            "variable": t.get("variable", []),
            "brand_injection": t["brand_injection"],
            "do_not_copy": t["do_not_copy"],
            "analysis": t.get("analysis", {}),
            "applied_at": now_iso(),
            "brand": {
                "dir": str(brand_dir),
                "id": brand_json.get("id") or brand_dir.name,
                "name": brand_json.get("name") or brand_dir.name,
                "channel": brand_json.get("channel") or brand_json.get("name") or brand_dir.name,
                "logo_files": logos,
                "tokens": theme.get("tokens", {}),
                "fonts": theme.get("fonts", {}),
                "layout": theme.get("layout", {}),
                "watermark": theme.get("watermark", {}),
                "presenter": "presenter.png" if (brand_dir / "presenter.png").is_file() else "",
                "chibi": sorted(p.name for p in (brand_dir / "chibi").glob("*.png")) if (brand_dir / "chibi").is_dir() else [],
                "voice": read_json(brand_dir / "voice.json", {}) or {},
                "variables": {
                    "brand.name": brand_json.get("name") or brand_dir.name,
                    "brand.channel": brand_json.get("channel") or brand_json.get("name") or brand_dir.name,
                    "brand.logo": logos[0] if logos else "",
                    "brand.logo_files": logos,
                    "brand.watermark": theme.get("watermark", {}),
                    "brand.tokens": theme.get("tokens", {}),
                    "brand.fonts": theme.get("fonts", {}),
                    "brand.presenter": "presenter.png" if (brand_dir / "presenter.png").is_file() else "",
                    "brand.chibi": sorted(p.name for p in (brand_dir / "chibi").glob("*.png")) if (brand_dir / "chibi").is_dir() else [],
                    "brand.voice": read_json(brand_dir / "voice.json", {}) or {},
                },
            },
            "brand_checklist": [
                "片头出现 {{brand.name}}（%s）logo，使用 %s" % (brand_json.get("name") or brand_dir.name, ", ".join(logos)),
                "常驻品牌水印按 {{brand.watermark}} 注入，避开平台 UI 与字幕带",
                "片尾 2 秒品牌落版，含 {{brand.logo}} 与 {{brand.channel}}",
                "主色与强调色取自 theme.json：%s" % json.dumps(theme.get("tokens", {}), ensure_ascii=False),
                "禁止照抄项逐条核对：%s" % "；".join(t["do_not_copy"]),
            ],
        }
    out = wd / "design" / "style-template.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, applied)
    print("已套用模板：%s@%s -> %s" % (t["id"], t["_version"], out))
    print("品牌包：%s（logo：%s）" % (applied["brand"]["name"], ", ".join(logos)))
    print("下一步：按 design/style-template.json 写 STYLE.md 与 storyboard.json，再运行 style.py verify --workdir %s" % wd)
    _cli.report(template=t["id"], output=str(out), brand=applied["brand"]["id"], logos=logos)


def cmd_verify(args):
    wd = Path(args.workdir).expanduser().resolve()
    p = wd / "design" / "style-template.json"
    if not p.is_file():
        _cli.report(has_template=False)
        print("未使用风格模板：跳过品牌套用检查")
        return
    data = read_json(p, {}) or {}
    errs = []
    if not data.get("template_id"):
        errs.append("缺 template_id")
    brand = data.get("brand") or {}
    bdir = Path(brand.get("dir", ""))
    if not bdir.is_dir():
        errs.append("品牌包目录不存在：%s" % bdir)
    else:
        logos = brand_logos(bdir)
        if not logos:
            errs.append("品牌包缺 logo")
        for name in logos:
            if name not in (brand.get("logo_files") or []):
                errs.append("brand.logo_files 未登记 %s" % name)
    if not data.get("brand_checklist"):
        errs.append("缺 brand_checklist")
    style_md = wd / "design" / "STYLE.md"
    if style_md.is_file():
        from core import style_doc
        errs.extend(style_doc.check_file(style_md))
        text = style_md.read_text(encoding="utf-8", errors="replace")
        if not any(k in text for k in ("logo", "水印", "品牌", "{{brand.")):
            errs.append("STYLE.md 未写品牌注入（logo / 水印 / 品牌落版）")
    if errs:
        for e in errs:
            print("  - %s" % e, file=sys.stderr)
        _cli.fail(_cli.ERROR, "风格模板套用检查未通过")
    print("风格模板检查通过：%s（品牌：%s）" % (data.get("template_id"), brand.get("name")))
    _cli.report(valid=True, template=data.get("template_id"), brand=brand.get("id"))


def find_bin(name):
    env = shutil.which(name)
    if env:
        return env
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).is_file():
                return exe
        except Exception:
            pass
    root = SKILL_ROOT.parents[1]
    cands = [
        root / ".tools" / "ffmpeg-9.1-win64-shared" / "bin" / (name + ".exe"),
        root / ".tools" / "bin" / (name + ".exe"),
        root / ".tools" / "bin" / name,
    ]
    for c in cands:
        if c.is_file():
            return str(c)
    return None


def _ffmpeg_info(video, ffmpeg):
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", video],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    err = r.stderr or ""
    dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    duration = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 0.0
    vm = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    fm = re.search(r"(\d+(?:\.\d+)?)\s*fps", err)
    has_audio = bool(re.search(r"Stream #\d+:\d+.*Audio:", err))
    return {
        "duration_s": round(duration, 1),
        "width": int(vm[1]) if vm else 0,
        "height": int(vm[2]) if vm else 0,
        "fps": (fm[1] + " fps") if fm else "",
        "has_audio": has_audio,
    }


def probe(video, ffmpeg):
    info = _ffmpeg_info(video, ffmpeg)
    w, h = info["width"], info["height"]
    ffprobe = find_bin("ffprobe")
    if ffprobe:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate:format=duration", "-of", "json", video],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            data = json.loads(r.stdout or "{}")
            st = (data.get("streams") or [{}])[0]
            dur = float((data.get("format") or {}).get("duration") or info["duration_s"] or 0)
            w, h = st.get("width") or w, st.get("height") or h
            info["duration_s"] = round(dur, 1)
            if st.get("r_frame_rate"):
                info["fps"] = st.get("r_frame_rate")
    g = math.gcd(w, h) or 1
    info.update({"width": w, "height": h, "aspect": "%d:%d" % (w // g, h // g)})
    return info


def fetch_douyin(url, out_dir):
    m = re.search(r"(?:modal_id|aweme_id|video)[=/](\d+)", url)
    if not m:
        _cli.fail(_cli.USAGE, "无法从链接解析抖音视频 id：%s" % url)
    vid = m.group(1)
    ua = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
          "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    req = urllib.request.Request("https://www.iesdouyin.com/share/video/%s/" % vid, headers={"User-Agent": ua})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    html = html.replace("\\u002F", "/").replace("\\u0026", "&")

    def grab(pattern):
        mm = re.search(pattern, html)
        return mm.group(1) if mm else ""

    nick = grab(r'"nickname":"([^"]*)"')
    desc = grab(r'"desc":"([^"]*)"')
    try:
        desc = json.loads('"%s"' % desc)
    except Exception:
        pass
    cover = grab(r'"(https://p[^"]*douyinpic[^"]*)"').replace("&amp;", "&")
    video_id = grab(r'"play_addr":\{"uri":"([^"]+)"')
    if not video_id:
        _cli.fail(_cli.REMOTE_FAILED, "分享页里没有 play_addr，链接可能失效或需要登录")
    play = ("https://aweme.snssdk.com/aweme/v1/playwm/?line=0&logo_name=aweme_diversion_search"
            "&ratio=720p&video_id=%s" % video_id)
    dst = out_dir / "source.mp4"
    req = urllib.request.Request(play, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=180) as r, open(dst, "wb") as f:
        shutil.copyfileobj(r, f)
    cover_path = ""
    if cover:
        try:
            cpath = out_dir / "cover.jpg"
            req = urllib.request.Request(cover, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=30) as r, open(cpath, "wb") as f:
                shutil.copyfileobj(r, f)
            cover_path = str(cpath)
        except Exception:
            cover_path = ""
    return {"video_id": vid, "author": nick, "desc": desc, "cover_url": cover,
            "cover_path": cover_path, "video_path": str(dst), "source_url": url}


def detect_cuts(video, ffmpeg, threshold):
    vf = "select='gt(scene,%s)',metadata=print:file=-" % threshold
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", video, "-an", "-vf", vf, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    times = sorted(float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout or ""))
    times = [t for t in times if t > 0.3]
    if not times:
        return {"threshold": threshold, "count": 0, "per_min": 0.0, "median_shot_s": None,
                "p90_shot_s": None, "times": []}
    gaps = [b - a for a, b in zip(times, times[1:])]
    dur = max(times[-1], 1.0)
    gaps_sorted = sorted(gaps)
    median_gap = gaps_sorted[len(gaps_sorted) // 2] if gaps_sorted else None
    p90 = gaps_sorted[int(len(gaps_sorted) * 0.9)] if gaps_sorted else None
    return {
        "threshold": threshold,
        "count": len(times),
        "per_min": round(len(times) / dur * 60, 1),
        "median_shot_s": round(median_gap, 2) if median_gap is not None else None,
        "p90_shot_s": round(p90, 2) if p90 is not None else None,
        "times": [round(t, 2) for t in times],
    }


def analyze_shots(video, ffmpeg, cuts_times, dur, out_dir, portrait, long_side, width=160, sample_fps=15):
    """逐镜头实测：时长、帧间运动量、静止占比、亮度。只测数字，不判断类型。"""
    import numpy as np
    bounds = [0.0] + [t for t in sorted(cuts_times) if 0.3 < t < dur - 0.2] + [dur]
    bounds = sorted(set(round(b, 2) for b in bounds))
    # 低分辨率灰度流算帧间差
    h = max(2, int(round(width * (9.0 / 16.0) / 2.0)) * 2)
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video, "-an",
         "-vf", "fps=%d,scale=%d:-2,format=gray" % (sample_fps, width), "-f", "rawvideo", "-"],
        capture_output=True)
    raw = r.stdout or b""
    diffs = None
    lumas = None
    if len(raw) >= width * h * 2:
        frames = np.frombuffer(raw, dtype=np.uint8)[: (len(raw) // (width * h)) * width * h].reshape(-1, h, width).astype(np.float32)
        lumas = frames.reshape(len(frames), -1).mean(axis=1) / 255.0
        if len(frames) > 1:
            diffs = np.abs(frames[1:] - frames[:-1]).mean(axis=(1, 2)) / 255.0
    shots = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        if b - a < 0.05:
            continue
        item = {
            "index": i + 1,
            "start": round(a, 2),
            "end": round(b, 2),
            "duration_s": round(b - a, 2),
            "transition_in": "cut" if i > 0 else "start",
        }
        if diffs is not None and len(diffs):
            # diffs[k] 是第 k 帧到第 k+1 帧，时间约 (k+1)/sample_fps
            ts = (np.arange(len(diffs)) + 1) / sample_fps
            mask = (ts >= a) & (ts < b)
            if mask.any():
                seg = diffs[mask]
                item["motion_amount"] = round(float(seg.mean()), 4)
                item["static_ratio"] = round(float((seg < 0.002).mean()), 2)
                # 运动曲线：镜头内 5 等分采样，判断加速/减速/匀速
                if len(seg) >= 5:
                    bins = np.array_split(seg, 5)
                    curve = [round(float(x.mean()), 4) for x in bins]
                    peak = max(curve) or 1e-6
                    item["motion_curve"] = [round(x / peak, 2) for x in curve]
                    first, last = curve[0], curve[-1]
                    if last > first * 1.25 + 0.0005:
                        item["ease"] = "accelerating"
                    elif first > last * 1.25 + 0.0005:
                        item["ease"] = "decelerating"
                    else:
                        item["ease"] = "steady"
                if lumas is not None:
                    lt = np.arange(len(lumas)) / float(sample_fps)
                    lmask = (lt >= a) & (lt < b)
                    if lmask.any():
                        item["luma_mean"] = round(float(lumas[lmask].mean()), 2)
        shots.append(item)
    # 切点转场判别：切点前后 ±0.25s 内帧间差峰值宽度（窄=硬切，宽=叠化/渐变）
    transitions = []
    if diffs is not None and len(diffs):
        ts = (np.arange(len(diffs)) + 1) / sample_fps
        for ct in sorted(cuts_times):
            mask = (ts >= ct - 0.25) & (ts <= ct + 0.25)
            if not mask.any():
                continue
            seg = diffs[mask]
            peak = float(seg.max())
            if peak <= 0:
                continue
            width = int((seg > peak * 0.35).sum())
            kind = "cut" if width <= 2 else ("dissolve" if width <= 6 else "fade")
            transitions.append({"at": round(float(ct), 2), "type": kind,
                                "peak_motion": round(peak, 4), "width_s": round(width / float(sample_fps), 2)})
            for s in shots:
                if abs(s["start"] - ct) <= 0.15:
                    s["transition_in"] = kind
                    s["transition_peak_motion"] = round(peak, 4)
    # 每个镜头抽中间帧做一张表，便于核对版式
    sheet_path = ""
    tmp_dir = out_dir / "_frames_shots"
    if tmp_dir.is_dir():
        shutil.rmtree(tmp_dir)
    items = []
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(shots):
        mid = min(max((s["start"] + s["end"]) / 2, 0.1), max(dur - 0.1, 0.1))
        dst = tmp_dir / ("s%03d.jpg" % (i + 1))
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.2f" % mid, "-i", video,
                        "-frames:v", "1", "-vf", _scale_filter(portrait, 240), "-q:v", "3", str(dst)], check=False)
        if dst.is_file():
            items.append((dst, "#%d %.1fs 动%.3f" % (s["index"], s["duration_s"], s.get("motion_amount", 0.0))))
    if items:
        sheets = []
        per = SHEET_COLS * SHEET_ROWS
        for k in range(0, len(items), per):
            sp = out_dir / "shots" / ("shots_table_%02d.jpg" % (k // per + 1))
            sp.parent.mkdir(parents=True, exist_ok=True)
            if compose_sheet(items[k: k + per], sp):
                sheets.append(str(sp))
        sheet_path = sheets[0] if sheets else ""
    shutil.rmtree(tmp_dir, ignore_errors=True)
    data = {
        "note": "切点、时长、帧间运动量、静止占比、亮度为实测；镜头类型/转场只给了检测点，需看 shots 表与连续片段确认",
        "sample_fps": sample_fps,
        "duration_s": round(dur, 2),
        "cuts": [round(t, 2) for t in cuts_times],
        "transitions": transitions,
        "shots": shots,
        "aggregate": {
            "shots": len(shots),
            "median_motion": round(float(np.median([s.get("motion_amount", 0) for s in shots])), 4) if shots else 0,
            "median_frame_motion": round(float(np.median(diffs)), 4) if diffs is not None and len(diffs) else 0,
            "still_shots": [s["index"] for s in shots if s.get("static_ratio", 0) >= 0.6],
            "max_shot_s": max([s["duration_s"] for s in shots], default=0),
        },
    }
    write_json(out_dir / "shots.json", data)
    return data, sheet_path


def extract_segments(video, ffmpeg, out_dir, dur, cut_times, shots_data, portrait, long_side, max_segments=8):
    """连续段抽帧：开头/结尾/切点前后/运动峰值，产出帧序列 + sheet + 静音 clip，确保能看到动画连贯性。"""
    seg_root = out_dir / "segments"
    if seg_root.is_dir():
        shutil.rmtree(seg_root)
    seg_root.mkdir(parents=True)
    plans = []

    def add(start, end, reason, note=""):
        s = max(0.0, min(float(start), max(dur - 0.2, 0.0)))
        e = max(s + 0.4, min(float(end), dur))
        plans.append({"start": round(s, 2), "end": round(e, 2), "reason": reason, "note": note})

    add(0.0, min(3.2, dur), "opening", "开场钩子：看首屏入场与主动效")
    add(max(0.0, dur - 3.2), dur, "ending", "结尾：看收束/落版动效")
    if cut_times:
        if len(cut_times) > 4:
            idxs = sorted(set([0, len(cut_times) // 3, (2 * len(cut_times)) // 3, len(cut_times) - 1]))
            picked = [cut_times[i] for i in idxs]
        else:
            picked = list(cut_times)
        for t in picked:
            add(t - 0.7, t + 1.8, "cut", "切点前后：看转场与入场")
    shots = (shots_data or {}).get("shots") or []
    ranked = sorted([s for s in shots if (s.get("duration_s") or 0) >= 1.0],
                    key=lambda s: s.get("motion_amount", 0), reverse=True)
    for s in ranked[:2]:
        add(s["start"], s["start"] + 3.2, "motion_peak", "运动峰值镜头 #%s（运动量 %.3f）" % (
            s.get("index"), s.get("motion_amount", 0)))
    plans.sort(key=lambda p: p["start"])
    kept = []
    for p in plans:
        if kept and p["start"] < kept[-1]["end"] - 0.5:
            continue
        kept.append(p)
    kept = kept[:max_segments]
    fps = 6
    out = []
    for i, p in enumerate(kept):
        sid = "seg-%02d-%s" % (i + 1, p["reason"])
        d = seg_root / sid
        fdir = d / "frames"
        fdir.mkdir(parents=True, exist_ok=True)
        length = p["end"] - p["start"]
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", "%.2f" % p["start"], "-t", "%.2f" % length, "-i", video,
                        "-vf", "fps=%d,%s" % (fps, _scale_filter(portrait, long_side)),
                        "-q:v", "3", str(fdir / "f_%04d.jpg")], check=False)
        files = sorted(fdir.glob("f_*.jpg"))
        items = [(f, "t=%.2fs" % (p["start"] + k / fps)) for k, f in enumerate(files)]
        sheet = d / "sheet.jpg"
        if items:
            compose_sheet(items, sheet, cols=4, rows=max(1, math.ceil(len(items) / 4)))
        clip = d / "clip.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", "%.2f" % p["start"], "-t", "%.2f" % length, "-i", video,
                        "-an", "-vf", "fps=%d,%s" % (fps, _scale_filter(portrait, long_side)),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", "-preset", "veryfast",
                        str(clip)], check=False)
        meta = dict(p, id=sid, fps=fps, frames=len(files),
                    sheet=str(sheet) if sheet.is_file() else "",
                    clip=str(clip) if clip.is_file() else "",
                    frames_dir=str(fdir))
        write_json(d / "meta.json", meta)
        out.append(meta)
    write_json(seg_root / "index.json", {"duration_s": round(dur, 2), "fps": fps, "segments": out})
    return out


def _fmt_ts(sec):
    sec = int(round(sec))
    return "%02d:%02d" % (sec // 60, sec % 60)


def _load_font(size=18):
    from PIL import ImageFont
    for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _scale_filter(portrait, long_side):
    if portrait:
        return "scale=-2:%d" % long_side
    return "scale=%d:-2" % long_side


def extract_uniform(video, ffmpeg, out_dir, interval, limit, portrait, long_side):
    tmp = out_dir / "_frames_uniform"
    if tmp.is_dir():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    fps = 1.0 / max(interval, 0.01)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-vf", "fps=%.6f,%s" % (fps, _scale_filter(portrait, long_side)),
                    "-frames:v", str(limit), "-q:v", "2", str(tmp / "f_%05d.jpg")], check=False)
    files = sorted(tmp.glob("f_*.jpg"))
    return [(p, (i * interval)) for i, p in enumerate(files)]


def extract_opening(video, ffmpeg, out_dir, seconds, portrait, long_side):
    tmp = out_dir / "_frames_open"
    if tmp.is_dir():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-t", str(seconds), "-vf", "fps=1,%s" % _scale_filter(portrait, long_side),
                    "-frames:v", str(seconds), "-q:v", "2", str(tmp / "o_%05d.jpg")], check=False)
    files = sorted(tmp.glob("o_*.jpg"))
    return [(p, float(i)) for i, p in enumerate(files)]


def extract_at(video, ffmpeg, out_dir, times, portrait, long_side):
    tmp = out_dir / "_frames_cuts"
    if tmp.is_dir():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    out = []
    for i, t in enumerate(times):
        dst = tmp / ("c_%03d.jpg" % i)
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.2f" % t, "-i", video,
                        "-frames:v", "1", "-vf", _scale_filter(portrait, long_side), "-q:v", "2", str(dst)],
                       check=False)
        if dst.is_file():
            out.append((dst, t))
    return out


def compose_sheet(items, out_path, cols=SHEET_COLS, rows=SHEET_ROWS, title=""):
    from PIL import Image, ImageDraw
    if not items:
        return None
    imgs = [(Image.open(p).convert("RGB"), label) for p, label in items]
    cell_w = max(im.width for im, _ in imgs)
    cell_h = max(im.height for im, _ in imgs)
    pad, label_h = 8, 28
    rows_n = min(rows, math.ceil(len(imgs) / cols))
    sheet_w = cols * cell_w + (cols + 1) * pad
    sheet_h = rows_n * (cell_h + label_h) + (rows_n + 1) * pad
    canvas = Image.new("RGB", (sheet_w, sheet_h), (18, 18, 18))
    draw = ImageDraw.Draw(canvas)
    font = _load_font(18)
    for i, (im, label) in enumerate(imgs):
        r, c = divmod(i, cols)
        if r >= rows:
            break
        x = pad + c * (cell_w + pad) + (cell_w - im.width) // 2
        y = pad + r * (cell_h + label_h + pad)
        canvas.paste(im, (x, y))
        draw.text((pad + c * (cell_w + pad) + 6, y + cell_h + 4), label, fill=(255, 255, 255), font=font)
    canvas.save(out_path, quality=88)
    return out_path


def frame_metrics(path, t):
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.open(path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    h, w = luma.shape
    bands = [round(float(luma[: h // 3].mean()), 1),
             round(float(luma[h // 3: 2 * h // 3].mean()), 1),
             round(float(luma[2 * h // 3:].mean()), 1)]
    gray = im.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = np.asarray(gray, dtype=np.float32)
    edge_all = round(float((edges > 40).mean()) * 100, 1)
    edge_bottom = round(float((edges[int(h * 0.7):] > 40).mean()) * 100, 1)
    q = im.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or []
    counts = sorted(q.getcolors() or [], reverse=True)
    total = w * h
    colors = []
    for cnt, idx in counts[:4]:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        colors.append(["#%02x%02x%02x" % (r, g, b), round(100.0 * cnt / total, 1)])
    return {
        "t": round(t, 1),
        "luma": round(float(luma.mean()), 1),
        "rgb": [int(arr[:, :, 0].mean()), int(arr[:, :, 1].mean()), int(arr[:, :, 2].mean())],
        "band_luma": bands,
        "edge_pct": edge_all,
        "edge_bottom_pct": edge_bottom,
        "colors": colors,
    }


def aggregate_palette(metrics):
    """把各抽样帧的主色按占比加权汇总成全片主色板 + 明暗气质。"""
    weights = {}
    lumas = []
    for m in metrics or []:
        if m.get("luma") is not None:
            lumas.append(float(m["luma"]))
        for hexv, share in m.get("colors") or []:
            weights[hexv] = weights.get(hexv, 0.0) + float(share)
    total = sum(weights.values()) or 1.0
    top = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)[:6]
    mean_luma = round(sum(lumas) / len(lumas), 1) if lumas else 0.0
    mood = "dark" if mean_luma < 70 else ("bright" if mean_luma > 175 else "mid")
    return {"colors": [[h, round(100.0 * w / total, 1)] for h, w in top],
            "mean_luma": mean_luma, "mood": mood}


def analyze_text_layout(video, ffmpeg, dur, portrait, long_side, max_samples=12):
    """用边缘投影估计上屏文字带（无 OCR 依赖）：返回文字块在各区域的命中率与典型位置。
    只做版面估计，不识别文字内容；识别文字需 OCR，未装时在 ocr 字段标出。"""
    import numpy as np
    n = max(2, min(max_samples, int(dur) if dur >= 2 else 2))
    w = 96
    h = int(round(w * (16.0 / 9.0) if portrait else w * 9.0 / 16.0))
    h = max(2, h // 2 * 2)
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video, "-an",
         "-vf", "fps=%.4f,scale=%d:%d,format=gray" % (min(n / max(dur, 1.0), 2.0), w, h), "-frames:v", str(n),
         "-f", "rawvideo", "-"], capture_output=True)
    raw = r.stdout or b""
    fbytes = w * h
    if len(raw) < fbytes:
        return {"samples": 0, "bands": [], "note": "抽帧失败"}
    frames = np.frombuffer(raw, dtype=np.uint8)[: (len(raw) // fbytes) * fbytes].reshape(-1, h, w).astype(np.float32)
    region_hits = {"top": 0, "middle": 0, "bottom": 0}
    block_rows = []
    samples = 0
    for fr in frames:
        # 边缘强度：水平/垂直梯度
        gx = np.abs(np.diff(fr, axis=1, prepend=fr[:, :1]))
        gy = np.abs(np.diff(fr, axis=0, prepend=fr[:1, :]))
        edge = (gx + gy) > 60
        row_density = edge.mean(axis=1)
        mean_d = float(row_density.mean())
        thr = max(0.03, mean_d * 1.8)
        hot = row_density > thr
        samples += 1
        # 合并连续行成文字块（行间空隙 ≤ 1 行）
        i = 0
        seen_regions = set()
        while i < h:
            if not hot[i]:
                i += 1
                continue
            j = i
            gap = 0
            while j < h and gap <= 1:
                if hot[j]:
                    gap = 0
                else:
                    gap += 1
                j += 1
            y0, y1 = i, j - gap
            hh = (y1 - y0) / float(h)
            if 0.02 <= hh <= 0.45:
                cy = (y0 + y1) / 2.0 / h
                region = "top" if cy < 0.36 else ("middle" if cy < 0.66 else "bottom")
                seen_regions.add(region)
                block_rows.append({"region": region, "y0": round(y0 / float(h), 2),
                                   "y1": round(y1 / float(h), 2), "height": round(hh, 2)})
            i = j
        for reg in seen_regions:
            region_hits[reg] += 1
    bands = []
    for reg in ("top", "middle", "bottom"):
        rows = [b for b in block_rows if b["region"] == reg]
        if not rows:
            continue
        bands.append({
            "region": reg,
            "freq": round(region_hits[reg] / float(max(samples, 1)), 2),
            "avg_y0": round(sum(b["y0"] for b in rows) / len(rows), 2),
            "avg_y1": round(sum(b["y1"] for b in rows) / len(rows), 2),
            "avg_height": round(sum(b["height"] for b in rows) / len(rows), 2),
        })
    bands.sort(key=lambda b: b["freq"], reverse=True)
    return {
        "samples": samples,
        "bands": bands,
        "ocr": "未安装 OCR（tesseract/pytesseract），仅按边缘投影估计文字带位置；文字内容与字体名需人工/OCR 核验",
    }


def analyze_audio(video, ffmpeg, out_dir):
    import numpy as np
    m4a = out_dir / "audio.m4a"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-vn", "-c:a", "aac", "-b:a", "128k", str(m4a)], check=False)
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video, "-vn",
                        "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    raw = r.stdout or b""
    if len(raw) < 3200:
        return {"present": False, "audio_path": str(m4a) if m4a.is_file() else "",
                "note": "未解出音轨"}
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    win = 8000
    n = len(x) // win
    if n == 0:
        return {"present": False, "audio_path": "", "note": "音轨过短"}
    frames = x[: n * win].reshape(n, win)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-9)
    thresh = -40.0
    active = db > thresh
    active_ratio = float(active.mean())
    active_db = db[active]
    segs = []
    start = None
    for i, a in enumerate(active):
        if not a and start is None:
            start = i
        if a and start is not None:
            if (i - start) * 0.5 >= 1.0:
                segs.append({"start": round(start * 0.5, 1), "end": round(i * 0.5, 1)})
            start = None
    if start is not None and (n - start) * 0.5 >= 1.0:
        segs.append({"start": round(start * 0.5, 1), "end": round(n * 0.5, 1)})
    per5 = []
    for i in range(0, n, 10):
        chunk = db[i: i + 10]
        per5.append(round(float(chunk.mean()), 1))
    # 音频触发点：响度突增（≥8dB）视为音效/重音候选，0.5s 窗口
    cues = []
    for i in range(1, n):
        if db[i] > -35 and db[i] - db[i - 1] >= 8:
            at = round(i * 0.5, 1)
            if cues and at - cues[-1]["at"] < 0.6:
                if db[i] > cues[-1]["db"]:
                    cues[-1] = {"at": at, "kind": "onset", "db": round(float(db[i]), 1)}
                continue
            cues.append({"at": at, "kind": "onset", "db": round(float(db[i]), 1)})
    return {
        "cues": cues[:40],
        "speech_segments": [s for s in segs if (s["end"] - s["start"]) >= 0.8][:40],
        "present": True,
        "audio_path": str(m4a) if m4a.is_file() else "",
        "threshold_db": thresh,
        "active_ratio": round(active_ratio, 2),
        "median_active_db": round(float(np.median(active_db)), 1) if len(active_db) else None,
        "p95_db": round(float(np.percentile(db, 95)), 1),
        "min_db": round(float(db.min()), 1),
        "max_db": round(float(db.max()), 1),
        "envelope_std_db": round(float(np.std(active_db)), 1) if len(active_db) else None,
        "silence_segments": segs[:40],
        "rms_db_per_5s": per5,
        "note": "响度与静音段为实测；音色、BGM 曲风、音效类型需试听 audio.m4a 确认",
    }


def cmd_analyze(args):
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    src = args.source
    meta = {"source_url": "", "author": "", "desc": "", "cover_url": ""}
    if src.startswith("http"):
        fetched = fetch_douyin(src, out_dir)
        meta.update(fetched)
        video = fetched["video_path"]
    else:
        video = str(Path(src).expanduser().resolve())
        if not Path(video).is_file():
            _cli.fail(_cli.USAGE, "找不到视频文件：%s" % src)
        meta["video_path"] = video
    ffmpeg = find_bin("ffmpeg")
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "找不到 ffmpeg，请先安装 ffmpeg")
    info = probe(video, ffmpeg)
    dur = max(1.0, info["duration_s"])
    w, h = info["width"], info["height"]
    portrait = h > w
    long_side = 400 if portrait else 480

    # 1) 抽帧总览（兼容旧产物）
    sheet = out_dir / "sheet.jpg"
    fps = "%.4f" % min(12.0 / dur, 1.0)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-vf", "fps=%s,scale=480:-1,tile=3x4" % fps, "-frames:v", "1", str(sheet)], check=False)

    # 2) 镜头切换检测
    cuts = detect_cuts(video, ffmpeg, args.cuts_threshold)

    # 3) 带时间戳的时间轴抽帧表
    sheets_dir = out_dir / "sheets"
    if sheets_dir.is_dir():
        shutil.rmtree(sheets_dir)
    sheets_dir.mkdir(parents=True)
    n_sheets = args.sheets or (6 if dur <= 300 else 8)
    total_frames = n_sheets * SHEET_COLS * SHEET_ROWS
    interval = dur / total_frames
    uniform = extract_uniform(video, ffmpeg, out_dir, interval, total_frames, portrait, long_side)
    timeline_sheets = []
    metrics = []
    for s in range(0, len(uniform), SHEET_COLS * SHEET_ROWS):
        chunk = uniform[s: s + SHEET_COLS * SHEET_ROWS]
        items = [(p, "t=%s" % _fmt_ts(t)) for p, t in chunk]
        out = sheets_dir / ("timeline_%02d.jpg" % (s // (SHEET_COLS * SHEET_ROWS) + 1))
        if compose_sheet(items, out):
            timeline_sheets.append(str(out))
        for p, t in chunk:
            metrics.append(frame_metrics(p, t))

    # 4) 开头 16 秒逐秒表
    opening_items = extract_opening(video, ffmpeg, out_dir, 16, portrait, long_side)
    opening_sheet = ""
    if opening_items:
        op = sheets_dir / "opening_16s.jpg"
        if compose_sheet([(p, "t=%s" % _fmt_ts(t)) for p, t in opening_items], op):
            opening_sheet = str(op)

    # 5) 镜头切换代表帧表
    cut_times = cuts.get("times") or []
    if cut_times:
        if len(cut_times) > 24:
            step = len(cut_times) / 24.0
            picked = [cut_times[int(i * step)] for i in range(24)]
        else:
            picked = cut_times
        picked = sorted(set([0.5] + [min(t + 0.15, dur - 0.1) for t in picked]))
        cut_items = extract_at(video, ffmpeg, out_dir, picked, portrait, long_side)
        cuts_sheet = ""
        if cut_items:
            cp = sheets_dir / "cuts_representative.jpg"
            if compose_sheet([(p, "cut t=%s" % _fmt_ts(t)) for p, t in cut_items], cp):
                cuts_sheet = str(cp)
    else:
        cuts_sheet = ""

    # 6) 音频
    if info.get("has_audio"):
        audio = analyze_audio(video, ffmpeg, out_dir)
    else:
        audio = {"present": False, "note": "视频无音轨"}

    # 清理临时帧
    for tmp in ("_frames_uniform", "_frames_open", "_frames_cuts"):
        d = out_dir / tmp
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)

    # 7) 逐镜头实测（切点、时长、运动量、静止占比、镜头表）
    shots_data, shots_sheet = analyze_shots(video, ffmpeg, cut_times, dur, out_dir, portrait, long_side)

    # 8) 连续段抽帧（开头/结尾/切点前后/运动峰值）：帧序列 + sheet + 静音 clip
    segments = extract_segments(video, ffmpeg, out_dir, dur, cut_times, shots_data, portrait, long_side)

    # 9) 全片色板与文字带版面估计（Analysis 2.0）
    palette = aggregate_palette(metrics)
    text_layout = analyze_text_layout(video, ffmpeg, dur, portrait, long_side)

    # 10) popost 本地拆解后端（describe/measure，0 credits；未安装自动跳过）
    popost_info = None
    if not getattr(args, "no_popost", False):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import popost_analysis  # noqa: E402
        speech = bool(getattr(args, "popost_speech", False))
        popost_info = popost_analysis.describe(video, out_dir / "popost",
                                               timeout=getattr(args, "popost_timeout", 900),
                                               no_speech=not speech, no_sound=not speech)

    result = dict(meta)
    result.update(info)
    result["cuts"] = cuts
    result["shots"] = shots_data["shots"]
    result["transitions"] = shots_data.get("transitions", [])
    result["motion_aggregate"] = shots_data["aggregate"]
    result["audio"] = audio
    result["palette"] = palette
    result["text_layout"] = text_layout
    result["popost"] = popost_info
    result["frames"] = metrics
    result["artifacts"] = {
        "video": video,
        "cover": meta.get("cover_path", ""),
        "audio": audio.get("audio_path", ""),
        "sheet": str(sheet) if sheet.is_file() else "",
        "timeline_sheets": timeline_sheets,
        "opening_sheet": opening_sheet,
        "cuts_sheet": cuts_sheet,
        "shots_sheet": shots_sheet,
        "shots_json": str(out_dir / "shots.json"),
        "segments_dir": str(out_dir / "segments"),
        "segments": segments,
    }
    result["sampling"] = {"interval_s": round(interval, 2), "frames": len(uniform)}
    result["analyzed_at"] = now_iso()
    write_json(out_dir / "analysis.json", result)

    print("作者：%s" % (meta.get("author") or "未知"))
    print("文案：%s" % (meta.get("desc") or "")[:120])
    print("规格：%sx%s · %ss · %s · 音轨:%s" % (
        info["width"], info["height"], info["duration_s"], info["aspect"], "有" if info.get("has_audio") else "无"))
    print("镜头切换：%d 次 · %.1f 次/分 · 中位镜头 %.2fs · P90 %.2fs" % (
        cuts["count"], cuts["per_min"], cuts["median_shot_s"] or 0, cuts["p90_shot_s"] or 0))
    if audio.get("present"):
        print("音频：活跃占比 %.0f%% · 人声段中位 %.1fdB · 静音段 %d 处（响度实测，音色需试听）" % (
            audio["active_ratio"] * 100, audio.get("median_active_db") or 0, len(audio.get("silence_segments") or [])))
    print("时间轴表：%d 张（间隔 %.2fs，共 %d 帧）" % (len(timeline_sheets), interval, len(uniform)))
    print("开头 16 秒表：%s" % (opening_sheet or "无"))
    print("切换代表帧：%s" % (cuts_sheet or "无"))
    print("抽帧总览：%s" % sheet)
    agg = shots_data["aggregate"]
    print("逐镜头实测：%d 镜 · 中位运动量 %.3f · 静止镜头 %s · 镜头表 %s" % (
        agg["shots"], agg["median_motion"], (agg["still_shots"] or "无"), shots_sheet or "无"))
    if meta.get("cover_path"):
        print("封面：%s" % meta.get("cover_path"))
    print("连续段：%d 段（开头/结尾/切点/运动峰值，6fps，帧序列 + sheet + clip）→ %s" % (
        len(segments), out_dir / "segments"))
    print("色板：%s · 明暗 %s · 平均亮度 %.0f" % (
        "、".join("%s %.0f%%" % (c[0], c[1]) for c in palette["colors"][:4]), palette["mood"], palette["mean_luma"]))
    if text_layout.get("bands"):
        print("文字带估计：%s" % "；".join("%s y=%.2f~%.2f 命中 %.0f%%" % (
            b["region"], b["avg_y0"], b["avg_y1"], b["freq"] * 100) for b in text_layout["bands"][:3]))
    if shots_data.get("transitions"):
        kinds = {}
        for tr in shots_data["transitions"]:
            kinds[tr["type"]] = kinds.get(tr["type"], 0) + 1
        print("转场估计：%s" % "、".join("%s×%d" % (k, v) for k, v in sorted(kinds.items())))
    if audio.get("present"):
        print("音频触发点：%d 处（响度突增候选）" % len(audio.get("cues") or []))
    if popost_info and popost_info.get("ok"):
        s = popost_info.get("summary") or {}
        print("popost 拆解：%d 镜 · %d 边界 %s · %d 个元素事件 · 相机 %s · 证据 %s（0 credits）" % (
            s.get("shots", 0), s.get("boundaries", 0), s.get("boundary_kinds") or {},
            s.get("events", 0), s.get("camera_kinds") or {}, popost_info.get("dir")))
        if popost_info.get("unrecovered"):
            print("popost 未恢复项：%d 条（写入模板 gaps）" % len(popost_info["unrecovered"]))
    elif popost_info is not None:
        print("popost 拆解跳过：%s" % (popost_info.get("error") or "不可用"))
    print("下一步：逐段读 segments/*/sheet.jpg 或 clip.mp4 核验连续动效，再按 templates/_schema.md 写 schema 3 模板")
    _cli.report(author=meta.get("author"), duration_s=info["duration_s"], sheet=str(sheet),
                analysis=str(out_dir / "analysis.json"), cuts=cuts["count"],
                timeline_sheets=len(timeline_sheets), segments=len(segments),
                segments_dir=str(out_dir / "segments"),
                popost=(popost_info or {}).get("summary"), popost_dir=(popost_info or {}).get("dir"))


def cmd_extract(args):
    """参考片证据 → schema 3 模板草案：实测字段自动填（节奏/运动/转场/色板/文字带/音频触发），
    风格文字字段留待填标记；标 draft=true，validate 时不做最新版严格检查。"""
    analysis_dir = Path(args.analysis).expanduser().resolve()
    data = read_json(analysis_dir / "analysis.json", {}) or {}
    if not data:
        _cli.fail(_cli.USAGE, "找不到 analysis.json：%s（先跑 style.py analyze）" % analysis_dir)
    src = {
        "url": data.get("source_url", ""),
        "duration_s": data.get("duration_s"),
        "aspect": data.get("aspect", ""),
        "resolution": "%sx%s" % (data.get("width") or 0, data.get("height") or 0),
    }
    cuts = data.get("cuts") or {}
    shots = data.get("shots") or []
    agg = data.get("motion_aggregate") or {}
    audio = data.get("audio") or {}
    palette = data.get("palette") or {}
    layout = data.get("text_layout") or {}
    transitions = data.get("transitions") or []
    still_max = max([s.get("static_ratio", 0) for s in shots], default=0)
    measured = {
        "cuts_per_min": cuts.get("per_min"),
        "median_shot_s": cuts.get("median_shot_s"),
        "p90_shot_s": cuts.get("p90_shot_s"),
        "audio_active_ratio": audio.get("active_ratio"),
        "median_motion": agg.get("median_motion"),
        "still_ratio_max": still_max,
    }
    # popost 本地拆解证据（describe/measure）：实测切点、转场类型、相机、元素事件 → 模板可执行字段
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import popost_analysis  # noqa: E402
    pop_dir = Path(args.popost).expanduser().resolve() if getattr(args, "popost", "") else (analysis_dir / "popost")
    measure = read_json(pop_dir / "measure.json", {}) or {}
    pop_meta = data.get("popost") or {}
    if not measure and pop_meta.get("measure_path"):
        measure = read_json(Path(pop_meta["measure_path"]), {}) or {}
    unrec = read_json(pop_dir / "unrecovered.json", {}) or {}
    unrecovered = unrec.get("unrecovered") or pop_meta.get("unrecovered") or []
    ps = popost_analysis.summarize_measure(measure) if measure else {}
    pop_transitions, pop_beats, pop_text_beats, pop_effects = [], [], [], []
    pop_camera = ""
    if ps:
        mfps = ps.get("fps") or 30.0
        measured.update({
            "cuts_per_min": ps.get("cuts_per_min"),
            "median_shot_s": ps.get("median_shot_s"),
            "p90_shot_s": ps.get("p90_shot_s"),
            "popost_motion_mean": ps.get("motion_mean"),
        })
        kind_map = {"cut": "cut", "fade": "fade", "flash": "flash", "dissolve": "dissolve",
                    "wipe": "wipe", "slide": "slide", "push": "slide", "cover": "slide", "reveal": "slide",
                    "whip": "whip", "zoom": "zoom", "spin": "zoom", "blur": "dissolve",
                    "shake": "flash", "glitch": "flash"}
        agg_tr = {}
        for b in measure.get("boundaries") or []:
            t = kind_map.get(b.get("kind"), "cut")
            dur = round(max((b.get("end", 0) - b.get("start", 0)) / mfps, 0), 2)
            item = agg_tr.setdefault(t, {"type": t, "count": 0, "durations": []})
            item["count"] += 1
            item["durations"].append(dur)
        for t, item in agg_tr.items():
            pop_transitions.append({"type": t, "count": item["count"],
                                    "duration_s": round(sum(item["durations"]) / len(item["durations"]), 2)})
        prim_by_how = {"scale": "pop", "fade": "pop", "slide": "slide-in", "move": "slide-in",
                       "wipe": "wipe-reveal", "type": "type-on", "rotate": "pop", "flip": "pop"}
        ev_index = 0
        for s in measure.get("shots") or []:
            for ev in s.get("events") or []:
                ev_index += 1
                if ev_index > 12:
                    break
                st, en = ev.get("start", 0), ev.get("end", 0)
                dur = max(round((en - st) / mfps, 2), 0.05)
                how = str(ev.get("how") or "fade")
                ease = ev.get("ease") if ev.get("ease") in ("linear", "in", "out", "in-out") else "out"
                box = ev.get("box") or [0, 0, 0, 0]
                trig = "@%s-%s（%.2fs）" % (st, en, st / mfps)
                pop_beats.append({"trigger": trig, "layer": "overlay",
                                  "primitive": prim_by_how.get(how, "pop"),
                                  "target": "event-%02d" % ev_index, "ease": ease,
                                  "duration_s": str(dur)})
                if len(pop_text_beats) < 6:
                    pop_text_beats.append({
                        "name": "事件%d（%s/%s）" % (ev_index, ev.get("kind"), how),
                        "trigger": trig,
                        "motion": "%s %s，缓动 %s%s，颜色 %s" % (
                            ev.get("kind"), how, ease,
                            "，过冲 %.2f" % ev["overshoot"] if ev.get("overshoot") else "",
                            ev.get("colour") or "（未知）"),
                        "use": "画面元素，区域 x %.0f%%-%.0f%% / y %.0f%%-%.0f%%" % (
                            box[0] * 100, (box[0] + box[2]) * 100, box[1] * 100, (box[1] + box[3]) * 100),
                    })
                if not any(x["name"] == how for x in pop_effects):
                    pop_effects.append({"name": how, "when": ev.get("kind") or "出现",
                                        "look": "%s，缓动 %s" % (how, ease), "duration": "%.2fs" % dur})
        cam_kinds = ps.get("camera_kinds") or {}
        pop_camera = "popost 实测相机：%s" % "、".join("%s×%d" % (k, v) for k, v in sorted(cam_kinds.items()))
        for s in measure.get("shots") or []:
            cam = s.get("camera") or {}
            if cam.get("moves"):
                pop_camera += "；关键帧推拉 %d 段" % len(cam["moves"])
            if cam.get("zoomPerS"):
                pop_camera += "；zoomPerS=%s" % cam["zoomPerS"]
                break
    trans_kinds = {}
    for tr in transitions:
        trans_kinds[tr.get("type")] = trans_kinds.get(tr.get("type"), 0) + 1
    trans_desc = "；".join("%s×%d" % (k, v) for k, v in sorted(trans_kinds.items())) or "（待核验）"
    if pop_transitions:
        trans_desc = "popost：" + "；".join("%s×%d(%ss)" % (x["type"], x["count"], x["duration_s"]) for x in pop_transitions)
    colors = palette.get("colors") or []
    color_desc = "、".join("%s(%.0f%%)" % (c[0], c[1]) for c in colors[:4]) or "（待填）"
    if ps and ps.get("palette"):
        color_desc = "popost：" + "、".join("%s(%.0f%%)" % (c[0], c[1] * 100) for c in ps["palette"][:4])
    bands = layout.get("bands") or []
    band_desc = "；".join("%s y=%.2f~%.2f 命中%.0f%%" % (b["region"], b["avg_y0"], b["avg_y1"], b["freq"] * 100)
                         for b in bands[:3]) or "（待核验）"
    cues = audio.get("cues") or []
    gaps = ["风格文字字段待人工填；置信度 low，填完按 analyze 证据复核后升 medium/high"]
    if layout.get("ocr"):
        gaps.append("文字内容/字体名未 OCR：" + layout["ocr"])
    if not audio.get("present"):
        gaps.append("无音轨或未解出音频：声音设计待核验")
    for u in unrecovered[:10]:
        if isinstance(u, dict) and u.get("what"):
            gaps.append("popost 未恢复：%s（%s）" % (u.get("what"), u.get("why") or "需看帧确认"))
    draft = {
        "schema": 3,
        "draft": True,
        "id": "%s/%s" % (args.type, args.author),
        "type": {"id": args.type, "name": args.type},
        "author": {"id": args.author, "name": args.author},
        "summary": "实测风格：%s 镜/分、中位镜头 %ss、%s" % (
            measured.get("cuts_per_min"), measured.get("median_shot_s") or "?", trans_desc),
        "description": "由 style.py analyze/extract 自动生成（时长 %ss，%d 镜，色板 %s）；人工确认后补充风格定位。" % (
            data.get("duration_s"), len(shots), color_desc),
        "tags": ["实测", "待补风格标签"],
        "fit_scenarios": ["（待填：适合场景）"],
        "replicate": ["（待填：复现要点，每条写清怎么动、什么时候动）"],
        "do_not_copy": ["禁止照抄原片素材与截图", "禁止照抄原片文案、标题与话题", "禁止照抄原片栏目名、作者水印与片尾卡"],
        "variable": ["品牌资产（logo/水印/配色/字体/音色）", "文案与章节", "素材与签名贴纸（{{asset.*}}）"],
        "narrative": {k: "（待填）" for k in S3_STR_FIELDS["narrative"]},
        "material_strategy": {k: "（待填）" for k in S3_STR_FIELDS["material_strategy"]},
        "motion_grammar": {k: ("（待填；%s）" % pop_camera if (k == "camera" and pop_camera) else "（待填）")
                           for k in S3_STR_FIELDS["motion_grammar"]},
        "editing_rhythm": {
            "measured": measured,
            "item_length": "（待填）",
            "voice_pace": "（待填）",
        },
        "composition": {
            "skeleton": "（待填）",
            "fixed_vs_variable": "（待填）",
            "hierarchy": ["（待填：视觉层级）"],
            "zones": [{"role": "（待填）", "content": "（待填）", "relative_area": "（待填）", "behavior": "（待填）"}],
        },
        "typography_captions": {
            "subtitle_style": "（待填；实测文字带：%s）" % band_desc,
            "title_style": "（待填）",
            "keyword_highlight": "（待填）",
            "font_feel": "（待填）",
            "subtitle_limits": {"lines": "（待填）", "max_chars_per_line": "（待填）", "relative_height": "（待填）"},
        },
        "visual_grammar": {"style_kind": "（待填）", "motif": "（待填，无写「无」）", "forbidden": ["（待填，无写「无」）"]},
        "text_rules": {"max_chars_per_screen": "（待填）", "number_check": "（待填）", "note": "（待填）"},
        "generation_policy": {"allowed": ["（待填）"], "limits": "（待填）"},
        "material_brief": {
            "sources": ["实测画面素材", "官方来源截图/录屏", "生成素材（模板允许时）"],
            "image": {"standard": "16:9 横屏优先，短边 ≥ 720px，每镜 1-2 张"},
            "video": {"standard": "可选 B-roll，16:9，单段 ≤ 5s"},
            "screenshot": {"standard": "界面/数据截图，短边 ≥ 720px"},
            "text": {"standard": "每屏要点 ≤ 20 字，数字与专名核对"},
            "article": {"standard": "来源文章正文摘要，标明出处"},
            "website": {"standard": "官方页面链接或整页截图"},
        },
        "color_atmosphere": {
            "roles": "推断：实测主色 %s（popost/抽样帧加权；注入时由 {{brand.tokens.*}} 覆盖）" % color_desc,
            "mood": "推断：%s（平均亮度 %.0f）" % (palette.get("mood") or "（待填）", palette.get("mean_luma") or 0),
            "texture": "（待填）",
        },
        "sound_design": {
            "voice": "（待填；实测活跃占比 %s）" % audio.get("active_ratio"),
            "bgm": "（待填）",
            "sfx_triggers": "实测响度突增 %d 处（%s）；类型待试听" % (
                len(cues), ", ".join("%.1fs" % c["at"] for c in cues[:6]) or "无"),
            "silence": "实测静音段 %d 处" % len(audio.get("silence_segments") or []),
        },
        "brand_slots": {"defaults": "左上角常驻 {{brand.logo}}；片尾品牌落版（{{brand.logo}} + {{brand.channel}}）",
                        "overrides": []},
        "engine_hint": "garden-skills",
        "motion_metrics": {"median_motion": agg.get("median_motion"), "still_ratio_max": still_max,
                           "cuts_per_min": measured.get("cuts_per_min"),
                           "popost_motion_mean": ps.get("motion_mean") if ps else None},
        "transitions": (pop_transitions or [{"type": "cut", "duration_s": 0, "count": 0, "note": "popost 未测到转场"}]
                        if ps else ([{"type": k, "count": v} for k, v in sorted(trans_kinds.items())]
                                    or [{"type": "cut", "duration_s": 0}])),
        "beat_sheet": pop_beats,
        "effects": pop_effects,
        "narrative_animation": ({
            "role": "（待填：叙事动画在画面里的职责）",
            "layer_stack": ["素材层", "叙事元素层", "字幕层", "品牌层"],
            "timing": {"enter": "（按 beat_sheet duration_s）", "hold": "（待填）", "stagger": "（待填）", "exit": "（待填）"},
            "text_beats": pop_text_beats,
        } if pop_text_beats else {}),
        "analysis": {
            "basis": [
                "analysis.json 实测：镜头切换 %s 次/分，中位镜头 %ss，中位运动量 %s，转场 %s" % (
                    measured.get("cuts_per_min"), measured.get("median_shot_s") or "?",
                    agg.get("median_motion"), trans_desc),
                "色板实测：%s；文字带估计：%s" % (color_desc, band_desc),
            ] + (["popost 本地拆解：%d 镜 / %d 边界 %s / %d 事件 / 相机 %s；证据目录 %s（0 credits）" % (
                ps.get("shots", 0), ps.get("boundaries", 0), ps.get("boundary_kinds") or {},
                ps.get("events", 0), ps.get("camera_kinds") or {}, pop_dir)] if ps else []) + [
                "artifacts：%s" % ", ".join(
                    str((data.get("artifacts") or {}).get(k) or "") for k in
                    ("sheet", "opening_sheet", "cuts_sheet", "shots_sheet", "segments_dir") if (data.get("artifacts") or {}).get(k)),
            ],
            "confidence": "low",
            "confidence_by_dim": {k: "low" for k in DIMS3},
            "gaps": gaps,
        },
        "source": src,
        "extracted_from": str(analysis_dir),
        "extracted_at": now_iso(),
    }
    # material_strategy.types 是数组字段，单独放，避免上面占位串覆盖
    draft["material_strategy"] = {k: "（待填）" for k in S3_STR_FIELDS["material_strategy"]}
    draft["material_strategy"]["types"] = ["（待填：素材类型与优先级）"]
    draft["material_strategy"]["evidence_ratio"] = "（待填：如「实拍/新闻画面/截图/图表约 80%，口播约 20%，生成仅兜底」）"
    draft["asset_manifest"] = [
        {"id": "evidence", "kind": "collected_screenshot", "required": True, "count": "2-4 张",
         "spec": "官方/权威报道页面截图，16:9 或可裁切，短边 ≥720px，带来源标注与出处", "use": "证据镜头"},
        {"id": "graphics", "kind": "generated_infographic", "required": False, "count": "按需",
         "spec": "无公开素材时的图表/信息图兜底，不替代真实截图", "use": "兜底信息图"},
    ]
    if not draft.get("effects"):
        draft.pop("effects", None)
    if not draft.get("narrative_animation"):
        draft.pop("narrative_animation", None)
    if not draft.get("beat_sheet"):
        draft.pop("beat_sheet", None)
    out = TEMPLATES / args.type / args.author / "v0.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, draft)
    print("模板草案已生成：%s" % out)
    print("已自动填：source 规格、editing_rhythm.measured、motion_metrics、transitions、色板与文字带估计、音频触发点")
    if ps:
        print("popost 实测映射：transitions %d 类、beat_sheet %d 条、text_beats %d 条、effects %d 类" % (
            len(pop_transitions), len(pop_beats), len(pop_text_beats), len(pop_effects)))
    print("待人工确认：narrative/motion_grammar/visual_grammar 等风格文字字段与 replicate；engine_hint 默认 garden-skills")
    print("填完运行：python scripts/style/style.py validate")
    _cli.report(draft=str(out), measured=measured,
                next="人工填模板文字字段后 validate；validate 通过后 index 更新索引")


def build_parser():
    p = argparse.ArgumentParser(description="kivi-video-style-reuse 风格模板库")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("list")
    sp.add_argument("--type")
    sp.add_argument("--author")
    sp.set_defaults(func=cmd_list)
    sp = sub.add_parser("show")
    sp.add_argument("id")
    sp.set_defaults(func=cmd_show)
    sp = sub.add_parser("apply")
    sp.add_argument("id")
    sp.add_argument("--workdir", required=True)
    sp.add_argument("--brand")
    sp.set_defaults(func=cmd_apply)
    sp = sub.add_parser("verify")
    sp.add_argument("--workdir", required=True)
    sp.set_defaults(func=cmd_verify)
    sp = sub.add_parser("validate")
    sp.set_defaults(func=cmd_validate)
    sp = sub.add_parser("index")
    sp.set_defaults(func=cmd_index)
    sp = sub.add_parser("analyze")
    sp.add_argument("source")
    sp.add_argument("--out", required=True)
    sp.add_argument("--sheets", type=int, default=0)
    sp.add_argument("--cuts-threshold", type=float, default=0.3)
    sp.add_argument("--no-popost", action="store_true", help="不调用 popost describe（默认自动调用，0 credits）")
    sp.add_argument("--popost-timeout", type=int, default=900)
    sp.add_argument("--popost-speech", action="store_true", help="允许 popost 做语音/听辨（可能计费，默认关）")
    sp.set_defaults(func=cmd_analyze)
    sp = sub.add_parser("extract")
    sp.add_argument("--analysis", required=True)
    sp.add_argument("--type", required=True)
    sp.add_argument("--author", required=True)
    sp.add_argument("--popost", default="", help="popost describe 输出目录（默认 <analysis>/popost）")
    sp.set_defaults(func=cmd_extract)
    return p


def main():
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    _cli.run(main)
