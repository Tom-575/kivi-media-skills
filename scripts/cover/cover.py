"""封面生成：封面模板库、参考封面拆解、prompt 渲染与生图调用。

  python scripts/cover/cover.py list
  python scripts/cover/cover.py show <template-id>
  python scripts/cover/cover.py validate [template-id]
  python scripts/cover/cover.py index
  python scripts/cover/cover.py extract --image <参考封面> --id <模板id> --name <名称> [--reference <来源说明>]
  python scripts/cover/cover.py generate --template <id> --title "标题" --subject "主体" \
      [--workdir <wd>] [--subtitle ...] [--bullets ...] [--tags ...] [--brand <品牌>] \
      [--aspect 16:9] [--width 1280 --height 720] [--out cover.png] [--seed 42] [--model zimage] \
      [--dry-run] [--yes]

不加 --yes 只渲染 prompt 与 cover.json（预览），加 --yes 才调用 scripts/image/gen.py 生图。
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import now_iso, read_json, write_json  # noqa: E402
from core import config, project  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
COVERS_DIR = Path(os.environ.get("KIVI_COVER_TEMPLATES") or (SKILL_ROOT / "templates" / "covers"))
INDEX = COVERS_DIR / "index.json"
ALLOWED_VARS = [
    "content.title", "content.subject", "content.subtitle", "content.bullets", "content.tags",
    "brand.name", "aspect", "aspect_note",
]
BUILTIN_VARS = ("aspect", "aspect_note")
DEFAULT_TEXT_GUARD = "画面中所有中文文字必须笔画准确、逐字照写，不得增删改字，不出现乱码、错别字、无意义英文或额外水印。"
VAR_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def _version_num(version):
    m = re.match(r"v(\d+)$", version or "")
    return int(m.group(1)) if m else -1


def template_files():
    return sorted(p for p in COVERS_DIR.glob("*/v*.json") if p.is_file())


def load_all():
    out = []
    for p in template_files():
        t = read_json(p, {}) or {}
        t["_path"] = str(p)
        t["_version"] = p.stem
        out.append(t)
    return out


def find_template(tid):
    base, _, ver = tid.partition("@")
    matches = [t for t in load_all() if t.get("id") == base]
    if ver:
        matches = [t for t in matches if t["_version"] == ver]
    if not matches:
        return None
    matches.sort(key=lambda t: _version_num(t["_version"]))
    return matches[-1]


def _s(v):
    return isinstance(v, str) and bool(v.strip())


def _brand_literals():
    names = set()
    root = project.brands_dir()
    if root.is_dir():
        for bj in root.glob("*/brand.json"):
            d = read_json(bj, {}) or {}
            for k in ("name", "id"):
                v = (d.get(k) or "").strip()
                if len(v) >= 2:
                    names.add(v)
    return sorted(names)


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def validate_template(t, path=None):
    errs = []
    if not isinstance(t, dict):
        return ["模板必须是 JSON 对象"]
    if t.get("schema") != 1:
        errs.append("schema 必须为 1")
    if path is not None and t.get("id") != path.parent.name:
        errs.append("id 必须与目录名一致：%s" % path.parent.name)
    for k in ("id", "name", "summary"):
        if not _s(t.get(k)):
            errs.append("%s 不能为空" % k)
    if t.get("status") not in ("ready", "draft"):
        errs.append("status 必须是 ready 或 draft")
    if not (isinstance(t.get("tags"), list) and t["tags"]):
        errs.append("tags 不能为空数组")
    aspects = t.get("aspects") or {}
    supported = aspects.get("supported") or []
    if not supported:
        errs.append("aspects.supported 不能为空")
    if aspects.get("default") not in supported:
        errs.append("aspects.default 必须在 supported 中")
    resolutions = aspects.get("resolutions") or {}
    for asp in supported:
        res = str(resolutions.get(asp) or "")
        if not re.match(r"^\d+x\d+$", res):
            errs.append("aspects.resolutions.%s 需要写成 宽x高" % asp)
    if t.get("text_mode") != "model":
        errs.append("text_mode 固定为 model")
    layout = t.get("layout") or {}
    zones = layout.get("zones") or []
    if not isinstance(zones, list) or not zones:
        errs.append("layout.zones 不能为空")
    else:
        for i, z in enumerate(zones):
            if not isinstance(z, dict) or not _s(z.get("zone")) or not _s(z.get("content")):
                errs.append("layout.zones[%d] 需要 zone/content" % i)
    for k in ("subject", "whitespace", "readability"):
        if not _s(layout.get(k)):
            errs.append("layout.%s 不能为空" % k)
    typo = t.get("typography") or {}
    for k in ("title_style", "subtitle_style", "highlight"):
        if not _s(typo.get(k)):
            errs.append("typography.%s 不能为空" % k)
    limits = typo.get("max_title_chars") or {}
    for asp in supported:
        if not isinstance(limits.get(asp), int) or limits.get(asp) <= 0:
            errs.append("typography.max_title_chars.%s 需要正整数" % asp)
    palette = t.get("palette") or {}
    for k in ("roles", "mood", "texture"):
        if not _s(palette.get(k)):
            errs.append("palette.%s 不能为空" % k)

    prompt = t.get("prompt") or {}
    positive = prompt.get("positive") or ""
    if not _s(positive):
        errs.append("prompt.positive 不能为空")
    else:
        for need in ("{{content.title}}", "{{content.subject}}"):
            if need not in positive:
                errs.append("prompt.positive 必须包含 %s" % need)
    if not _s(prompt.get("negative")):
        errs.append("prompt.negative 不能为空")
    if not _s(prompt.get("text_guard")):
        errs.append("prompt.text_guard 不能为空")
    notes = prompt.get("aspect_notes") or {}
    for asp in supported:
        if not _s(notes.get(asp)):
            errs.append("prompt.aspect_notes.%s 不能为空" % asp)

    variables = t.get("variables") or {}
    required = variables.get("required") or []
    optional = variables.get("optional") or []
    if "content.title" not in required or "content.subject" not in required:
        errs.append("variables.required 必须包含 content.title 与 content.subject")
    for v in list(required) + list(optional):
        if v not in ALLOWED_VARS:
            errs.append("变量 %s 不在允许列表：%s" % (v, ", ".join(ALLOWED_VARS)))
    declared = set(required) | set(optional) | set(BUILTIN_VARS)
    blocks = prompt.get("optional_blocks") or []
    if not isinstance(blocks, list):
        errs.append("prompt.optional_blocks 必须是数组")
        blocks = []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict) or not _s(b.get("var")) or not _s(b.get("text")):
            errs.append("prompt.optional_blocks[%d] 需要 var/text" % i)
        elif b["var"] not in optional:
            errs.append("prompt.optional_blocks[%d].var 必须在 variables.optional 中：%s" % (i, b["var"]))
    texts = [positive, prompt.get("text_guard") or "", prompt.get("negative") or ""]
    texts += [str(v) for v in notes.values()]
    texts += [str(b.get("text") or "") for b in blocks if isinstance(b, dict)]
    for txt in texts:
        for var in VAR_RE.findall(txt):
            if var not in declared:
                errs.append("prompt 使用了未声明变量 {{%s}}" % var)

    slots = t.get("brand_slots") or {}
    for k in ("name", "logo", "watermark"):
        if not _s(slots.get(k)):
            errs.append("brand_slots.%s 不能为空" % k)
    source = t.get("source")
    if not isinstance(source, dict) or not _s(source.get("kind")):
        errs.append("source 需要包含 kind")
    dnc = t.get("do_not_copy") or []
    if not isinstance(dnc, list) or len(dnc) < 3:
        errs.append("do_not_copy 至少 3 条")
    else:
        for need in ("纯文字封面", "纯色底封面"):
            if need not in dnc:
                errs.append("do_not_copy 必须包含「%s」" % need)

    joined = "\n".join(_strings(t))
    for lit in _brand_literals():
        if lit in joined:
            errs.append("模板含硬编码品牌名「%s」：改为变量占位 {{brand.name}}" % lit)
    return errs


def render_text(text, values):
    def sub(m):
        key = m.group(1).strip()
        if key not in values:
            raise KeyError(key)
        return str(values[key])
    return VAR_RE.sub(sub, text)


def build_prompt(tpl, values):
    prompt = tpl["prompt"]
    parts = [render_text(prompt["positive"], values)]
    for block in prompt.get("optional_blocks") or []:
        if str(values.get(block["var"]) or "").strip():
            parts.append(render_text(block["text"], values))
    parts.append(prompt.get("text_guard") or DEFAULT_TEXT_GUARD)
    positive = " ".join(p.strip() for p in parts if p.strip())
    negative = render_text(prompt.get("negative") or "", values)
    return positive, negative


def image_size(path):
    try:
        data = Path(path).read_bytes()[:65536]
    except OSError:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg_len
    return None


def _brand_name(brand_ref, wd, explicit):
    ref = brand_ref or project.default_brand()
    if not ref:
        return ""
    bdir = project.resolve_brand(ref, wd)
    if bdir and bdir.is_dir():
        bj = read_json(bdir / "brand.json", {}) or {}
        return (bj.get("name") or bj.get("channel") or ref).strip()
    if explicit:
        _cli.fail(_cli.NEED_USER, "找不到品牌包：%s（检查 --brand 或品牌目录）" % ref)
    return ""


def cmd_list(_args):
    rows = []
    for t in load_all():
        rows.append({
            "id": t.get("id"),
            "version": t.get("_version"),
            "name": t.get("name"),
            "status": t.get("status"),
            "aspects": (t.get("aspects") or {}).get("supported"),
            "tags": t.get("tags"),
            "summary": t.get("summary"),
        })
    _cli.report(templates=rows)
    print("封面模板（%d）：" % len(rows))
    for r in rows:
        print("  %-20s %-4s [%s] %s | %s" % (r["id"], r["version"], r["status"], r["name"], r["summary"]))


def cmd_show(args):
    t = find_template(args.template)
    if not t:
        _cli.fail(_cli.USAGE, "找不到封面模板：%s（先跑 cover.py list）" % args.template)
    _cli.report(template=t)
    print(json.dumps(t, ensure_ascii=False, indent=2))


def cmd_validate(args):
    files = template_files()
    if args.template:
        t = find_template(args.template)
        if not t:
            _cli.fail(_cli.USAGE, "找不到封面模板：%s" % args.template)
        files = [Path(t["_path"])]
    total = 0
    for p in files:
        t = read_json(p, {}) or {}
        errs = validate_template(t, p)
        total += len(errs)
        print("%s: %s" % (p.parent.name + "/" + p.stem, "ok" if not errs else "错误 %d" % len(errs)))
        for e in errs:
            print("  [错误] " + e)
    _cli.report(valid=total == 0, errors=total)
    if total:
        _cli.fail(_cli.ERROR, "封面模板校验未通过：%d 个错误" % total)
    print("封面模板校验通过（%d 个）" % len(files))


def cmd_index(_args):
    items = []
    all_t = load_all()
    latest = {}
    for t in all_t:
        tid = t.get("id")
        if tid not in latest or _version_num(t["_version"]) > _version_num(latest[tid]["_version"]):
            latest[tid] = t
    for t in sorted(all_t, key=lambda x: (x.get("id") or "", _version_num(x["_version"]))):
        p = Path(t["_path"])
        items.append({
            "id": t.get("id"),
            "version": t["_version"],
            "latest": latest.get(t.get("id")) is t,
            "name": t.get("name"),
            "summary": t.get("summary"),
            "status": t.get("status"),
            "aspects": {
                "default": (t.get("aspects") or {}).get("default"),
                "supported": (t.get("aspects") or {}).get("supported"),
            },
            "tags": t.get("tags"),
            "path": str(p.relative_to(SKILL_ROOT)),
        })
    data = {"schema": 1, "updated_at": now_iso(), "templates": items}
    write_json(INDEX, data)
    _cli.report(index=str(INDEX), count=len(items))
    print("已更新封面模板索引：%s（%d 个）" % (INDEX, len(items)))


def cmd_extract(args):
    img = Path(args.image).expanduser().resolve()
    if not img.is_file():
        _cli.fail(_cli.USAGE, "参考封面不存在：%s" % img)
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", args.id or ""):
        _cli.fail(_cli.USAGE, "--id 只用小写字母、数字和连字符，如 tech-news-flash")
    version = args.version if re.match(r"^v\d+$", args.version or "") else "v1"
    tdir = COVERS_DIR / args.id
    target = tdir / ("%s.json" % version)
    if target.exists():
        _cli.fail(_cli.NEED_USER, "模板已存在：%s（换 --id 或 --version v2）" % target)
    tdir.mkdir(parents=True, exist_ok=True)
    ref_name = "reference" + (img.suffix.lower() or ".png")
    shutil.copyfile(img, tdir / ref_name)
    scaffold = {
        "schema": 1,
        "id": args.id,
        "name": args.name,
        "summary": "",
        "status": "draft",
        "tags": [],
        "aspects": {
            "default": "16:9",
            "supported": ["16:9"],
            "resolutions": {"16:9": "1280x720"},
        },
        "text_mode": "model",
        "layout": {
            "zones": [{"zone": "", "content": ""}],
            "subject": "",
            "whitespace": "",
            "readability": "",
        },
        "typography": {
            "title_style": "",
            "subtitle_style": "",
            "max_title_chars": {"16:9": 18},
            "highlight": "",
        },
        "palette": {"roles": "", "mood": "", "texture": ""},
        "prompt": {
            "positive": "",
            "aspect_notes": {"16:9": ""},
            "optional_blocks": [
                {"var": "content.subtitle", "text": "画面加一行副标题，逐字照写：「{{content.subtitle}}」。"},
                {"var": "brand.name", "text": "画面角落加一行小字栏目名，逐字照写：「{{brand.name}}」。"},
            ],
            "negative": "纯文字封面，纯色背景，错别字，乱码，多余英文，水印，logo，低对比度，模糊，杂乱背景",
            "text_guard": DEFAULT_TEXT_GUARD,
        },
        "variables": {
            "required": ["content.title", "content.subject"],
            "optional": ["content.subtitle", "content.tags", "brand.name"],
            "descriptions": {
                "content.title": "封面主标题",
                "content.subject": "主视觉主体描述",
                "content.subtitle": "副标题",
                "content.tags": "角标短词",
                "brand.name": "栏目名或账号名",
            },
        },
        "brand_slots": {"name": "右下角小字栏目名", "logo": "左上角（后期叠加）", "watermark": "无"},
        "source": {"kind": "reference_image", "image": ref_name, "reference": args.reference or str(img)},
        "do_not_copy": [
            "纯文字封面",
            "纯色底封面",
            "参考封面的具体人物、角色与标识",
            "参考封面的原文字、账号名与水印",
        ],
    }
    write_json(target, scaffold)
    _cli.report(template=str(target), reference=str(tdir / ref_name), status="draft",
                next="看参考图按 templates/covers/_schema.md 填全字段，再跑 validate 与 index")
    print("已创建封面模板草稿：%s" % target)
    print("参考图：%s" % (tdir / ref_name))
    print("下一步：看参考图填全字段（status 改 ready），再跑 cover.py validate && cover.py index")


def cmd_generate(args):
    tpl = find_template(args.template)
    if not tpl:
        _cli.fail(_cli.USAGE, "找不到封面模板：%s（先跑 cover.py list）" % args.template)
    errs = validate_template(tpl, Path(tpl["_path"]))
    if errs:
        _cli.fail(_cli.ERROR, "封面模板校验未通过：%s" % "；".join(errs[:3]))

    wd = Path(args.workdir).expanduser().resolve() if args.workdir else None
    meta = read_json(wd / "meta.json", {}) if wd else {}
    script = read_json(wd / "script.json", {}) if wd else {}
    title = (args.title or meta.get("title") or script.get("title") or "").strip()
    subject = (args.subject or "").strip()
    if not title:
        _cli.fail(_cli.NEED_USER, "缺封面主标题：传 --title，或在 workdir/meta.json 写 title")
    if not subject:
        _cli.fail(_cli.NEED_USER, "缺主视觉主体：传 --subject，描述封面主体是什么")

    aspects = tpl["aspects"]
    aspect = args.aspect or (meta.get("aspect") if meta.get("aspect") in aspects["supported"] else None) or aspects["default"]
    if aspect not in aspects["supported"]:
        _cli.fail(_cli.USAGE, "画幅 %s 不支持，可选：%s" % (aspect, ", ".join(aspects["supported"])))
    limit = (tpl.get("typography") or {}).get("max_title_chars", {}).get(aspect)
    if limit and len(title) > limit:
        _cli.fail(_cli.NEED_USER, "主标题 %d 字超过模板上限 %d 字（%s）：缩短标题或换模板" % (len(title), limit, aspect))

    if args.width and args.height:
        width, height = args.width, args.height
    else:
        m = re.match(r"^(\d+)x(\d+)$", aspects["resolutions"][aspect])
        width, height = int(m.group(1)), int(m.group(2))

    brand_name = _brand_name(args.brand, wd, explicit=bool(args.brand))
    values = {
        "content.title": title,
        "content.subject": subject,
        "content.subtitle": (args.subtitle or "").strip(),
        "content.bullets": (args.bullets or "").strip(),
        "content.tags": (args.tags or "").strip(),
        "brand.name": brand_name,
        "aspect": aspect,
        "aspect_note": tpl["prompt"]["aspect_notes"][aspect],
    }
    descs = (tpl.get("variables") or {}).get("descriptions") or {}
    for var in (tpl.get("variables") or {}).get("required") or []:
        if not str(values.get(var) or "").strip():
            _cli.fail(_cli.NEED_USER, "模板 %s 缺必填变量 %s：%s" % (
                tpl["id"], var, descs.get(var) or "传对应参数"))
    try:
        positive, negative = build_prompt(tpl, values)
    except KeyError as exc:
        _cli.fail(_cli.ERROR, "prompt 变量未提供：%s" % exc)

    model = args.model or config.get("image.comfyui.model") or "zimage"
    seed = args.seed
    if args.out:
        out = Path(args.out).expanduser().resolve()
    else:
        base = (wd / "cover") if wd else (Path.cwd() / "cover-out")
        out = base / ("%s-%s.png" % (tpl["id"], aspect.replace(":", "x")))
    out.parent.mkdir(parents=True, exist_ok=True)
    prompt_md = out.parent / "prompt.md"
    cover_json = out.parent / "cover.json"

    prompt_text = "\n".join([
        "# 封面生成 prompt", "",
        "- 模板：%s@%s" % (tpl["id"], tpl["_version"]),
        "- 画幅：%s（%dx%d）" % (aspect, width, height),
        "- 标题：%s" % title,
        "- 主体：%s" % subject,
        "- 模型：%s" % model,
        "- 种子：%s" % (seed if seed is not None else "随机"),
        "", "## Positive", "", positive, "",
        "## Negative", "", negative, "",
    ])
    prompt_md.write_text(prompt_text, encoding="utf-8")

    cover = {
        "schema": 1,
        "template": tpl["id"],
        "version": tpl["_version"],
        "aspect": aspect,
        "width": width,
        "height": height,
        "title": title,
        "subject": subject,
        "subtitle": values["content.subtitle"],
        "bullets": values["content.bullets"],
        "tags": values["content.tags"],
        "brand": brand_name,
        "positive": positive,
        "negative": negative,
        "prompt_file": str(prompt_md),
        "image": "",
        "model": model,
        "seed": seed,
        "status": "preview",
        "created_at": now_iso(),
    }
    write_json(cover_json, cover)

    if args.dry_run or not args.yes:
        _cli.report(template=tpl["id"], version=tpl["_version"], aspect=aspect, width=width, height=height,
                    prompt=str(prompt_md), cover=str(cover_json), image="", preview=True,
                    next="确认 prompt 后加 --yes 执行生图")
        print("已渲染封面 prompt（预览）：%s" % prompt_md)
        print("画幅 %s / %dx%d / 标题「%s」" % (aspect, width, height, title))
        print("确认后加 --yes 生图。")
        return

    cmd = [sys.executable, str(SKILL_ROOT / "scripts" / "image" / "gen.py"),
           "--prompt", positive, "--out", str(out),
           "--width", str(width), "--height", str(height), "--model", model]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        cover["status"] = "failed"
        write_json(cover_json, cover)
        tail = (r.stderr.strip() or r.stdout.strip()).splitlines()
        msg = tail[-1] if tail else "未知错误"
        _cli.report(template=tpl["id"], version=tpl["_version"], prompt=str(prompt_md), cover=str(cover_json),
                    preview=False, image="")
        code = r.returncode if 0 < r.returncode < 9 else _cli.REMOTE_FAILED
        _cli.fail(code, "生图失败：%s" % msg)

    if not out.is_file() or out.stat().st_size < 1024:
        _cli.fail(_cli.REMOTE_FAILED, "生图返回成功但图片文件缺失或过小：%s" % out)
    dims = image_size(out)
    cover.update({
        "status": "done",
        "image": str(out),
        "bytes": out.stat().st_size,
        "image_size": "%dx%d" % dims if dims else "",
        "generated_at": now_iso(),
    })
    write_json(cover_json, cover)
    warn = ""
    if dims and tuple(dims) != (width, height):
        warn = "实际尺寸 %dx%d 与请求 %dx%d 不一致" % (dims[0], dims[1], width, height)
    _cli.report(template=tpl["id"], version=tpl["_version"], aspect=aspect, width=width, height=height,
                image=str(out), bytes=cover["bytes"], image_size=cover["image_size"],
                prompt=str(prompt_md), cover=str(cover_json), model=model, seed=seed,
                preview=False, warning=warn)
    print("已生成封面：%s（%s）" % (out, cover["image_size"] or "%dx%d" % (width, height)))
    print("prompt：%s" % prompt_md)
    if warn:
        print("注意：" + warn)


def main():
    ap = argparse.ArgumentParser(description="封面生成：模板库、参考图拆解、prompt 渲染与生图")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sp = sub.add_parser("show")
    sp.add_argument("template")
    sp = sub.add_parser("validate")
    sp.add_argument("template", nargs="?")
    sub.add_parser("index")
    sp = sub.add_parser("extract")
    sp.add_argument("--image", required=True)
    sp.add_argument("--id", required=True)
    sp.add_argument("--name", required=True)
    sp.add_argument("--reference", default="")
    sp.add_argument("--version", default="v1")
    sp = sub.add_parser("generate")
    sp.add_argument("--template", required=True)
    sp.add_argument("--title", default="")
    sp.add_argument("--subject", default="")
    sp.add_argument("--subtitle", default="")
    sp.add_argument("--bullets", default="")
    sp.add_argument("--tags", default="")
    sp.add_argument("--workdir", default="")
    sp.add_argument("--brand", default="")
    sp.add_argument("--aspect", default="")
    sp.add_argument("--width", type=int)
    sp.add_argument("--height", type=int)
    sp.add_argument("--out", default="")
    sp.add_argument("--seed", type=int)
    sp.add_argument("--model", default="")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    handlers = {
        "list": cmd_list, "show": cmd_show, "validate": cmd_validate, "index": cmd_index,
        "extract": cmd_extract, "generate": cmd_generate,
    }
    handlers[a.cmd](a)


if __name__ == "__main__":
    _cli.run(main)
