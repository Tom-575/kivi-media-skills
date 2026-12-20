"""风格模板库：索引、查看、选用、校验与参考片分析。

  python scripts/style/style.py list [--type <type-id>] [--author <author-id>]
  python scripts/style/style.py show <template-id>
  python scripts/style/style.py apply <template-id> --workdir <wd> [--brand <系列>]
  python scripts/style/style.py verify --workdir <wd>
  python scripts/style/style.py validate
  python scripts/style/style.py index
  python scripts/style/style.py analyze <url|video> --out <dir>
"""
import argparse
import json
import math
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


def template_files():
    return sorted(p for p in TEMPLATES.glob("*/*/template.json") if p.is_file())


def load_template(path):
    return read_json(path, {}) or {}


def load_all():
    out = []
    for p in template_files():
        t = load_template(p)
        t["_path"] = str(p)
        out.append(t)
    return out


def find_template(tid):
    for t in load_all():
        if t.get("id") == tid:
            return t
    return None


def validate_template(t):
    errs = []
    tid = t.get("id", "")
    if t.get("schema") != 1:
        errs.append("schema 必须是 1")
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
    for k in ("tags", "fit_scenarios", "replicate", "do_not_copy"):
        if not isinstance(t.get(k), list) or not t.get(k):
            errs.append("%s 必须是非空数组" % k)
    if len(t.get("do_not_copy") or []) < 3:
        errs.append("do_not_copy 至少 3 条")
    style = t.get("style") or {}
    for k in STYLE_KEYS:
        if not str(style.get(k, "")).strip():
            errs.append("缺 style.%s" % k)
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
    failed = []
    for t in all_t:
        errs = validate_template(t)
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
    for t in load_all():
        tid = t["type"]["id"]
        aid = t["author"]["id"]
        types.setdefault(tid, {"id": tid, "name": t["type"]["name"], "authors": {}})
        types[tid]["authors"].setdefault(aid, {"id": aid, "name": t["author"]["name"], "templates": []})
        types[tid]["authors"][aid]["templates"].append({
            "id": t["id"],
            "summary": t.get("summary", ""),
            "aspect": (t.get("source") or {}).get("aspect"),
            "duration_s": (t.get("source") or {}).get("duration_s"),
            "tags": t.get("tags", []),
            "path": str(Path(t["_path"]).relative_to(SKILL_ROOT)),
        })
    out = {"schema": 1, "updated_at": now_iso(), "types": []}
    for tid in sorted(types):
        typ = types[tid]
        authors = [typ["authors"][a] for a in sorted(typ["authors"])]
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
            for t in aut.get("templates", []):
                rows += 1
                print("    - %s | %s | %ss | %s" % (
                    t["id"], t["aspect"], t.get("duration_s"), t["summary"]))
    if not rows:
        print("没有匹配的模板")
    _cli.report(count=rows)


def cmd_show(args):
    t = find_template(args.id)
    if not t:
        _cli.fail(_cli.USAGE, "找不到模板：%s（python scripts/style/style.py list）" % args.id)
    print("%s" % t["id"])
    print("类型：%s (%s)" % (t["type"]["name"], t["type"]["id"]))
    print("作者：%s (%s)" % (t["author"]["name"], t["author"]["id"]))
    src = t.get("source") or {}
    print("来源：%s" % src.get("url", ""))
    print("规格：%s · %s · %ss · %s 章" % (src.get("aspect"), src.get("resolution"), src.get("duration_s"), src.get("chapters")))
    print("\n一句话：%s" % t["summary"])
    print("\n一段话：%s" % t["description"])
    print("\n风格拆解：")
    for k in STYLE_KEYS:
        print("  %s：%s" % (k, t["style"][k]))
    print("\n复现要点：")
    for x in t["replicate"]:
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
    applied = {
        "schema": 1,
        "template_id": t["id"],
        "type": t["type"],
        "author": t["author"],
        "summary": t["summary"],
        "description": t["description"],
        "style": t["style"],
        "replicate": t["replicate"],
        "brand_injection": t["brand_injection"],
        "do_not_copy": t["do_not_copy"],
        "applied_at": now_iso(),
        "brand": {
            "dir": str(brand_dir),
            "id": brand_json.get("id") or brand_dir.name,
            "name": brand_json.get("name") or brand_dir.name,
            "logo_files": logos,
            "tokens": theme.get("tokens", {}),
            "fonts": theme.get("fonts", {}),
            "watermark": theme.get("watermark", {}),
        },
        "brand_checklist": [
            "片头出现 LazyCat / %s logo，使用 %s" % (brand_json.get("name") or "品牌", ", ".join(logos)),
            "全片右下角常驻品牌水印，避开平台 UI 与字幕带",
            "片尾 2 秒品牌落版，含 LazyCat 标识与栏目名",
            "主色与强调色取自 theme.json：%s" % json.dumps(theme.get("tokens", {}), ensure_ascii=False),
            "禁止照抄项逐条核对：%s" % "；".join(t["do_not_copy"]),
        ],
    }
    out = wd / "design" / "style-template.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, applied)
    print("已套用模板：%s -> %s" % (t["id"], out))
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
        text = style_md.read_text(encoding="utf-8", errors="replace")
        if not any(k in text for k in ("logo", "LazyCat", "水印", "品牌")):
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


def probe(video):
    ffprobe = find_bin("ffprobe")
    if not ffprobe:
        _cli.fail(_cli.DEPS, "找不到 ffprobe，请先安装 ffmpeg")
    r = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate:format=duration", "-of", "json", video],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        _cli.fail(_cli.ERROR, "ffprobe 失败：%s" % (r.stderr or "").strip()[:300])
    data = json.loads(r.stdout or "{}")
    st = (data.get("streams") or [{}])[0]
    dur = float((data.get("format") or {}).get("duration") or 0)
    w, h = st.get("width") or 0, st.get("height") or 0
    g = math.gcd(w, h) or 1
    return {"duration_s": round(dur, 1), "width": w, "height": h,
            "fps": st.get("r_frame_rate"), "aspect": "%d:%d" % (w // g, h // g)}


def fetch_douyin(url, out_dir):
    m = re.search(r"(?:modal_id|aweme_id|video)/(\d+)", url)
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
    with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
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
    info = probe(video)
    ffmpeg = find_bin("ffmpeg")
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "找不到 ffmpeg，请先安装 ffmpeg")
    sheet = out_dir / "sheet.jpg"
    dur = max(1.0, info["duration_s"])
    fps = "%.4f" % min(12.0 / dur, 1.0)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-vf", "fps=%s,scale=480:-1,tile=3x4" % fps, "-frames:v", "1", str(sheet)], check=False)
    result = dict(meta)
    result.update(info)
    result["sheet"] = str(sheet)
    result["analyzed_at"] = now_iso()
    write_json(out_dir / "analysis.json", result)
    print("作者：%s" % (meta.get("author") or "未知"))
    print("文案：%s" % (meta.get("desc") or "")[:120])
    print("规格：%sx%s · %ss · %s" % (info["width"], info["height"], info["duration_s"], info["aspect"]))
    print("抽帧总览：%s" % sheet)
    if meta.get("cover_path"):
        print("封面：%s" % meta["cover_path"])
    print("下一步：读总览图与封面，按 templates/_schema.md 写 template.json，再运行 style.py validate && style.py index")
    _cli.report(author=meta.get("author"), duration_s=info["duration_s"], sheet=str(sheet), analysis=str(out_dir / "analysis.json"))


def build_parser():
    p = argparse.ArgumentParser(description="kivi-style 风格模板库")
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
    sp.set_defaults(func=cmd_analyze)
    return p


def main():
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    _cli.run(main)
