"""按模板 asset_manifest 生成签名素材：方格纸信息图、贴纸 PNG、AI 情景短剧、品牌口播图。

  python scripts/material/gen_assets.py --workdir <wd> [--force]

读取 design/style-template.json 的 asset_manifest，产出写到 assets/generated/ 并登记 manifest.json。
生图/视频模型未配置时用 Pillow + ffmpeg 程序化生成兜底，manifest 里标 source=procedural。
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import now_iso, read_json, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]

GREEN = (24, 82, 68)
GREEN_LINE = (42, 112, 92)
CREAM = (253, 248, 236)
WHITE = (255, 255, 255)
INK = (31, 61, 51)
YELLOW = (255, 226, 110)
RED = (232, 78, 62)
ORANGE = (242, 138, 133)
BLUE = (86, 150, 196)
SKIN = (247, 214, 190)


def _font(size, bold=True):
    cands = [
        os.environ.get("KIVI_FONT", ""),
        "C:/Windows/Fonts/NotoSansSC-VF.ttf",
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]
    from PIL import ImageFont
    for p in cands:
        if p and Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    cand = SKILL_ROOT / "ffmpeg.exe"
    if cand.is_file():
        return str(cand)
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def _wrap(text, font, max_width, draw):
    lines = []
    for para in str(text or "").split("\n"):
        cur = ""
        for ch in para:
            if draw.textlength(cur + ch, font=font) <= max_width:
                cur += ch
            else:
                if cur:
                    lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines


def _grid_bg(w, h):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), GREEN)
    d = ImageDraw.Draw(im)
    step = 48
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=GREEN_LINE, width=2)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=GREEN_LINE, width=2)
    return im


def _sticker(shape, size=512):
    """画带白描边的贴纸（超采样 + alpha 膨胀做白边）。"""
    from PIL import Image, ImageDraw, ImageFilter
    ss = 2
    s = size * ss
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s // 2
    lw = max(6, s // 64)

    if shape == "computer":
        d.rounded_rectangle([s * 0.16, s * 0.14, s * 0.84, s * 0.62], radius=s * 0.06,
                            fill=(246, 235, 210, 255), outline=INK + (255,), width=lw)
        d.rounded_rectangle([s * 0.23, s * 0.21, s * 0.77, s * 0.54], radius=s * 0.03,
                            fill=(30, 74, 64, 255), outline=INK + (255,), width=lw)
        d.rectangle([s * 0.30, s * 0.27, s * 0.70, s * 0.30], fill=(160, 225, 190, 255))
        d.rectangle([s * 0.30, s * 0.34, s * 0.58, s * 0.37], fill=(255, 226, 110, 255))
        d.rounded_rectangle([s * 0.44, s * 0.62, s * 0.56, s * 0.72], radius=s * 0.02,
                            fill=(226, 212, 180, 255), outline=INK + (255,), width=lw)
        d.rounded_rectangle([s * 0.22, s * 0.72, s * 0.78, s * 0.86], radius=s * 0.03,
                            fill=(246, 235, 210, 255), outline=INK + (255,), width=lw)
        for i in range(5):
            x = s * (0.28 + i * 0.09)
            d.rectangle([x, s * 0.76, x + s * 0.06, s * 0.82], fill=(200, 186, 156, 255))
    elif shape == "car":
        d.rounded_rectangle([s * 0.10, s * 0.46, s * 0.90, s * 0.72], radius=s * 0.08,
                            fill=ORANGE + (255,), outline=INK + (255,), width=lw)
        d.polygon([(s * 0.28, s * 0.46), (s * 0.38, s * 0.28), (s * 0.64, s * 0.28), (s * 0.74, s * 0.46)],
                  fill=ORANGE + (255,), outline=INK + (255,))
        d.rounded_rectangle([s * 0.36, s * 0.32, s * 0.62, s * 0.45], radius=s * 0.03, fill=(200, 235, 245, 255))
        for cx in (0.28, 0.72):
            d.ellipse([s * (cx - 0.09), s * 0.64, s * (cx + 0.09), s * 0.82], fill=INK + (255,))
            d.ellipse([s * (cx - 0.035), s * 0.695, s * (cx + 0.035), s * 0.765], fill=CREAM + (255,))
    elif shape == "shop":
        d.rounded_rectangle([s * 0.18, s * 0.34, s * 0.82, s * 0.86], radius=s * 0.04,
                            fill=CREAM + (255,), outline=INK + (255,), width=lw)
        d.rectangle([s * 0.18, s * 0.34, s * 0.82, s * 0.48], fill=RED + (255,), outline=INK + (255,), width=lw)
        for i in range(4):
            x = s * (0.18 + i * 0.16)
            d.rectangle([x, s * 0.34, x + s * 0.08, s * 0.48], fill=WHITE + (255,))
        d.rectangle([s * 0.40, s * 0.58, s * 0.60, s * 0.86], fill=(120, 190, 170, 255), outline=INK + (255,), width=lw)
        d.rectangle([s * 0.74, s * 0.12, s * 0.80, s * 0.86], fill=WHITE + (255,), outline=INK + (255,), width=lw)
        for i in range(5):
            y = s * (0.16 + i * 0.14)
            d.rectangle([s * 0.74, y, s * 0.80, y + s * 0.07], fill=RED + (255,))
    elif shape == "printer":
        d.rounded_rectangle([s * 0.18, s * 0.38, s * 0.82, s * 0.76], radius=s * 0.06,
                            fill=(230, 224, 208, 255), outline=INK + (255,), width=lw)
        d.rounded_rectangle([s * 0.30, s * 0.14, s * 0.70, s * 0.42], radius=s * 0.02,
                            fill=WHITE + (255,), outline=INK + (255,), width=lw)
        for i in range(3):
            y = s * (0.20 + i * 0.06)
            d.line([(s * 0.36, y), (s * 0.64, y)], fill=(120, 120, 120, 255), width=max(2, s // 128))
        d.rounded_rectangle([s * 0.30, s * 0.70, s * 0.70, s * 0.90], radius=s * 0.02,
                            fill=WHITE + (255,), outline=INK + (255,), width=lw)
        d.rectangle([s * 0.66, s * 0.46, s * 0.74, s * 0.54], fill=ORANGE + (255,), outline=INK + (255,), width=lw)
    elif shape == "chibi":
        d.ellipse([s * 0.22, s * 0.10, s * 0.78, s * 0.66], fill=SKIN + (255,), outline=INK + (255,), width=lw)
        d.pieslice([s * 0.18, s * 0.04, s * 0.82, s * 0.62], 180, 360, fill=(240, 140, 70, 255), outline=INK + (255,), width=lw)
        d.ellipse([s * 0.34, s * 0.38, s * 0.42, s * 0.46], fill=INK + (255,))
        d.ellipse([s * 0.58, s * 0.38, s * 0.66, s * 0.46], fill=INK + (255,))
        d.arc([s * 0.42, s * 0.44, s * 0.58, s * 0.58], 10, 170, fill=RED + (255,), width=lw)
        d.polygon([(s * 0.34, s * 0.68), (s * 0.66, s * 0.68), (s * 0.76, s * 0.94), (s * 0.24, s * 0.94)],
                  fill=(120, 180, 210, 255), outline=INK + (255,))
        d.rounded_rectangle([s * 0.42, s * 0.72, s * 0.58, s * 0.82], radius=s * 0.02, fill=CREAM + (255,))
    else:
        d.ellipse([s * 0.18, s * 0.18, s * 0.82, s * 0.82], fill=YELLOW + (255,), outline=INK + (255,), width=lw)
        d.polygon([(s * 0.36, s * 0.40), (s * 0.50, s * 0.56), (s * 0.64, s * 0.40), (s * 0.50, s * 0.72)],
                  fill=ORANGE + (255,))

    # 白描边：alpha 膨胀后垫在底层
    alpha = im.getchannel("A")
    pad = max(8, s // 28)
    dilated = alpha.filter(ImageFilter.MaxFilter(2 * (pad // 2) + 1))
    border = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    border.putalpha(dilated)
    white = Image.new("RGBA", (s, s), WHITE + (255,))
    white.putalpha(dilated)
    out = Image.alpha_composite(white, im)
    out = Image.alpha_composite(border, out)
    return out.resize((size, size), Image.LANCZOS)


def _paste_rotated(canvas, img, center, angle):
    rot = img.rotate(angle, expand=True, resample=2)
    x = int(center[0] - rot.width / 2)
    y = int(center[1] - rot.height / 2)
    canvas.alpha_composite(rot, (x, y))


def _note_card(w, h, fill=CREAM):
    from PIL import Image, ImageDraw
    card = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([12, 16, w + 12, h + 12], radius=18, fill=(0, 0, 0, 70))
    d.rounded_rectangle([8, 8, w, h], radius=16, fill=fill + (255,), outline=(40, 70, 58, 255), width=5)
    return card


def _pick_shapes(text, available):
    t = str(text or "")
    rules = [("computer", ("模型", "训练", "电脑", "智能体", "AI", "算力", "芯片")),
             ("car", ("开车", "汽车", "速度", "转发")),
             ("shop", ("店", "理发", "婚礼", "留言板", "社区")),
             ("printer", ("数据", "文本", "打印", "报告", "文档", "消息")),
             ("chibi", ("女儿", "少女", "拟人", "诗", "画", "音乐", "Claude", "孩子"))]
    picked = []
    for shape, kws in rules:
        if shape in available and any(k in t for k in kws) and shape not in picked:
            picked.append(shape)
    for shape in available:
        if len(picked) >= 2:
            break
        if shape not in picked:
            picked.append(shape)
    return picked[:2]


def make_infographic(scene, stickers, out_path, w=1920, h=1080):
    from PIL import Image, ImageDraw
    content = scene.get("content") or {}
    title = content.get("title") or content.get("text") or scene.get("goal") or ""
    kicker = content.get("kicker") or ""
    notes = content.get("notes") or content.get("items") or []
    if isinstance(notes, str):
        notes = [notes]
    if not notes:
        sub = content.get("sub") or ""
        if sub:
            notes = [sub]
    base = _grid_bg(w, h).convert("RGBA")

    # 主便签
    mw, mh = 920, 580
    main = _note_card(mw, mh)
    md = ImageDraw.Draw(main)
    if kicker:
        kf = _font(30)
        kw = int(md.textlength(kicker, font=kf)) + 44
        md.rounded_rectangle([42, 42, 42 + kw, 92], radius=25, fill=(42, 112, 92, 255))
        md.text((64, 50), kicker, font=kf, fill=CREAM + (255,))
    tfs = 60 if len(title) > 12 else 72
    tf = _font(tfs)
    lines = _wrap(title, tf, mw - 110, md)[:2]
    ty = 130
    line_h = int(tfs * 1.34)
    for ln in lines:
        # 荧光笔底条
        lw = int(md.textlength(ln, font=tf))
        md.rectangle([46, ty + int(tfs * 0.76), 54 + lw, ty + int(tfs * 1.25)], fill=(255, 226, 110, 255))
        md.text((48, ty), ln, font=tf, fill=INK + (255,))
        ty += line_h
    # 红笔下划线
    md.line([(50, ty + 10), (min(mw - 60, 50 + int(md.textlength(lines[0], font=tf)) if lines else 300), ty + 10)],
            fill=RED + (255,), width=8)
    nf = _font(36, bold=False)
    ny = ty + 40
    for note in notes[:5]:
        for ln in _wrap("· " + str(note), nf, mw - 120, md):
            if ny > mh - 70:
                break
            md.text((52, ny), ln, font=nf, fill=INK + (255,))
            ny += 48
    # 胶带
    for cx, cy in ((60, 30), (mw - 110, mh - 50)):
        md.rectangle([cx, cy, cx + 120, cy + 34], fill=(246, 220, 150, 210))
    _paste_rotated(base, main, (110 + mw // 2, 190 + mh // 2), -1.5)

    # 次便签
    if len(notes) > 2 or content.get("sub"):
        sw, sh = 560, 320
        side = _note_card(sw, sh)
        sd = ImageDraw.Draw(side)
        sf = _font(32, bold=False)
        text = content.get("sub") or "；".join(str(x) for x in notes[2:4])
        sy = 56
        for ln in _wrap(text, sf, sw - 100, sd)[:4]:
            sd.text((50, sy), ln, font=sf, fill=INK + (255,))
            sy += 52
        _paste_rotated(base, side, (1080 + sw // 2, 470 + sh // 2), 2.2)

    # 贴纸
    for i, shape in enumerate(_pick_shapes(title + " " + " ".join(str(x) for x in notes), stickers)):
        img = _sticker(shape, 300)
        pos = (1470, 190) if i == 0 else (1040, 760)
        _paste_rotated(base, img, pos, -6 if i == 0 else 5)

    base.convert("RGB").save(out_path, quality=92)
    return out_path


def make_skit(text, out_path, w=1920, h=1080, seconds=3.2, fps=15, bg_image=None):
    """程序化情景短剧：两个 chibi 角色 + 对话气泡 + 镜头缓推 + 左上「AI 生成」角标。"""
    from PIL import Image, ImageDraw
    ff = _ffmpeg()
    if not ff:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="kivi_skit_"))
    chibi = _sticker("chibi", 420)
    n = max(1, int(seconds * fps))
    bubble_text = (text or "这件事，没那么简单。").strip()
    for i in range(n):
        p = i / max(1, n - 1)
        if bg_image and Path(bg_image).is_file():
            im = Image.open(bg_image).convert("RGBA").resize((w, h), Image.LANCZOS)
            d = ImageDraw.Draw(im)
        else:
            im = Image.new("RGBA", (w, h), (236, 214, 186, 255))
            d = ImageDraw.Draw(im)
            # 背景：墙 + 地板
            d.rectangle([0, int(h * 0.72), w, h], fill=(196, 164, 130, 255))
            d.rectangle([int(w * 0.08), int(h * 0.18), int(w * 0.34), int(h * 0.52)], fill=(206, 230, 222, 255), outline=INK, width=6)
            d.line([(int(w * 0.21), int(h * 0.18)), (int(w * 0.21), int(h * 0.52))], fill=INK, width=5)
            d.line([(int(w * 0.08), int(h * 0.35)), (int(w * 0.34), int(h * 0.35))], fill=INK, width=5)
        # 镜头缓推
        zoom = 1.0 + 0.06 * p
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        bob = int(8 * math.sin(p * math.pi * 4))
        layer.alpha_composite(chibi, (int(w * 0.18), int(h * 0.28) + bob))
        layer.alpha_composite(chibi, (int(w * 0.58), int(h * 0.30) - bob))
        # 气泡
        bx, by = int(w * 0.30), int(h * 0.08)
        bw = min(w - bx - 120, 920)
        bf = _font(46)
        lines = _wrap(bubble_text, bf, bw - 90, ld)[:2]
        bh = 70 + len(lines) * 62
        ld.rounded_rectangle([bx, by, bx + bw, by + bh], radius=34, fill=CREAM + (255,), outline=INK + (255,), width=6)
        ld.polygon([(bx + 120, by + bh), (bx + 180, by + bh + 40), (bx + 220, by + bh)], fill=CREAM + (255,), outline=INK + (255,))
        for k, ln in enumerate(lines):
            ld.text((bx + 44, by + 36 + k * 62), ln, font=bf, fill=INK + (255,))
        if abs(zoom - 1.0) > 1e-3:
            layer = layer.resize((int(w * zoom), int(h * zoom)), Image.LANCZOS)
            im.alpha_composite(layer, ((w - layer.width) // 2, (h - layer.height) // 2))
        else:
            im.alpha_composite(layer)
        d = ImageDraw.Draw(im)
        # 左上 AI 生成角标
        bf2 = _font(30)
        d.rounded_rectangle([48, 40, 48 + 190, 40 + 56], radius=12, fill=(20, 20, 20, 210))
        d.text((70, 50), "AI 生成", font=bf2, fill=(255, 255, 255, 255))
        im.convert("RGB").save(tmp / ("f_%04d.jpg" % i), quality=90)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps),
                        "-i", str(tmp / "f_%04d.jpg"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "20", "-preset", "veryfast", str(out_path)], capture_output=True, text=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out_path if r.returncode == 0 and out_path.is_file() else None


def _model_available():
    r = subprocess.run([sys.executable, str(SKILL_ROOT / "scripts" / "image" / "gen.py"), "check"],
                       capture_output=True, text=True, timeout=30)
    return r.returncode == 0


def _model_generate(prompt, out, width, height, seed=0):
    cmd = [sys.executable, str(SKILL_ROOT / "scripts" / "image" / "gen.py"), "--prompt", prompt,
           "--out", str(out), "--width", str(width), "--height", str(height), "--seed", str(seed)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except Exception:
        return False
    return r.returncode == 0 and Path(out).is_file()


def _white_to_alpha(src, dst):
    """把模型生成的白底贴纸转成透明底（近白像素抠掉，边缘半透明过渡）。"""
    from PIL import Image
    im = Image.open(src).convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, _ = px[x, y]
            m = min(r, g, b)
            if m > 242:
                px[x, y] = (r, g, b, 0)
            elif m > 225:
                px[x, y] = (r, g, b, int(255 * (255 - m) / 30))
    im.save(dst)


def _load_template(wd, style_arg):
    if style_arg:
        p = Path(style_arg).expanduser()
        if p.is_file():
            return read_json(p, {}) or {}
        cand = SKILL_ROOT / "templates"
        for f in sorted(cand.glob("*/*/v*.json")):
            d = read_json(f, {}) or {}
            if d.get("id") == style_arg:
                return d
    p = wd / "design" / "style-template.json"
    if p.is_file():
        return read_json(p, {}) or {}
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--style", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--use-model", action="store_true", help="缺素材时优先调用本地生图模型（image.comfyui），不可用再程序化兜底")
    a = ap.parse_args()
    model_ok = _model_available() if a.use_model else False
    if a.use_model and not model_ok:
        print("本地生图服务不可用（检查 image.comfyui.base_url 与启动脚本），本次走程序化兜底")
    wd = Path(a.workdir).expanduser().resolve()
    tpl = _load_template(wd, a.style)
    manifest = tpl.get("asset_manifest") or []
    if not manifest:
        _cli.fail(_cli.USAGE, "模板没有 asset_manifest：先按 templates/_schema.md 补齐，再重跑")
    out_root = wd / "assets" / "generated"
    out_root.mkdir(parents=True, exist_ok=True)
    sb_path = wd / "design" / "storyboard.json"
    sb = read_json(sb_path, {}) or {}
    scenes = sb.get("scenes") or []
    generated = []
    missing = []

    for item in manifest:
        kind = item.get("kind")
        if kind == "generated_sticker":
            shapes = [x.get("shape") for x in (item.get("items") or []) if isinstance(x, dict)]
            shapes = [s for s in shapes if s] or ["computer", "car", "shop", "printer", "chibi"]
            sdir = out_root / "stickers"
            sdir.mkdir(parents=True, exist_ok=True)
            labels = {x.get("shape"): x.get("label") or x.get("shape") for x in (item.get("items") or [])
                      if isinstance(x, dict)}
            for shape in shapes:
                p = sdir / ("sticker-%s.png" % shape)
                src = "procedural"
                if a.force or not p.is_file():
                    if model_ok:
                        tmp = sdir / ("_model-%s.png" % shape)
                        prompt = ("白色背景上的扁平手绘贴纸插画：%s，粗白描边，复古科普插画风，居中，无文字，无阴影"
                                  % (labels.get(shape) or shape))
                        if _model_generate(prompt, tmp, 512, 512) and tmp.is_file():
                            try:
                                _white_to_alpha(tmp, p)
                                src = "local_model:comfyui"
                            except Exception:
                                _sticker(shape, 512).save(p)
                            finally:
                                tmp.unlink(missing_ok=True)
                        else:
                            _sticker(shape, 512).save(p)
                    else:
                        _sticker(shape, 512).save(p)
                generated.append({"kind": kind, "id": shape, "path": str(p.relative_to(wd)).replace("\\", "/"),
                                  "width": 512, "height": 512, "source": src})
        elif kind == "generated_infographic":
            idir = out_root / "infographic"
            idir.mkdir(parents=True, exist_ok=True)
            shapes = ["computer", "car", "shop", "printer", "chibi"]
            base = idir / "grid-paper-16x9.png"
            if a.force or not base.is_file():
                _grid_bg(1920, 1080).save(base, quality=92)
            generated.append({"kind": kind, "id": "grid-paper", "path": str(base.relative_to(wd)).replace("\\", "/"),
                              "width": 1920, "height": 1080, "source": "procedural"})
            inf_scenes = [sc for sc in scenes if any(
                isinstance(m, dict) and m.get("kind") == kind for m in (sc.get("media") or []))]
            if not inf_scenes:
                inf_scenes = [sc for sc in scenes if sc.get("type") in ("stickerBubble", "diagram", "timeline")]
            index = []
            for sc in inf_scenes:
                p = idir / ("infographic-%s.png" % sc.get("id", "scene"))
                if a.force or not p.is_file():
                    make_infographic(sc, shapes, p)
                index.append({"scene": sc.get("id"), "path": str(p.relative_to(wd)).replace("\\", "/")})
                generated.append({"kind": kind, "id": "infographic-%s" % sc.get("id"), "scene": sc.get("id"),
                                  "path": str(p.relative_to(wd)).replace("\\", "/"),
                                  "width": 1920, "height": 1080, "source": "procedural"})
            write_json(idir / "index.json", {"scenes": index})
        elif kind == "generated_video":
            vdir = out_root / "video"
            vdir.mkdir(parents=True, exist_ok=True)
            p = vdir / "ai-skit-01.mp4"
            if a.force or not p.is_file():
                hook = ""
                for sc in scenes:
                    c = sc.get("content") or {}
                    hook = c.get("text") or c.get("title") or ""
                    if hook:
                        break
                if not hook:
                    cp = wd / "copy.txt"
                    hook = cp.read_text(encoding="utf-8").strip().splitlines()[0] if cp.is_file() else ""
                keyframe = None
                if model_ok:
                    kp = vdir / "_model-skit-keyframe.png"
                    prompt = ("暖色房间里的情景短剧画面，两个卡通人物面对面说话，画面简洁，留出左上角空白，不要文字：%s"
                              % hook[:80])
                    if _model_generate(prompt, kp, 1920, 1080):
                        keyframe = kp
                make_skit(hook, p, bg_image=keyframe)
                if keyframe and keyframe.exists():
                    keyframe.unlink(missing_ok=True)
            if p.is_file():
                generated.append({"kind": kind, "id": "ai-skit-01", "path": str(p.relative_to(wd)).replace("\\", "/"),
                                  "width": 1920, "height": 1080, "duration_s": 3.2,
                                  "source": "local_model_keyframe+procedural_motion" if model_ok else "procedural_fallback"})
        elif kind == "brand_presenter":
            from core import brand as brand_assets
            brand = tpl.get("brand") or {}
            bdir = Path(brand.get("dir") or "")
            meta = read_json(wd / "meta.json", {}) or {}
            src = brand_assets.resolve_character(bdir, meta.get("character"))["presenter"] if bdir.is_dir() else bdir / "presenter.png"
            if src.is_file():
                pdir = out_root / "presenter"
                pdir.mkdir(parents=True, exist_ok=True)
                p = pdir / "presenter.png"
                if a.force or not p.is_file():
                    shutil.copyfile(src, p)
                generated.append({"kind": kind, "id": "presenter", "path": str(p.relative_to(wd)).replace("\\", "/"),
                                  "source": "brand"})
        elif kind in ("collected_screenshot", "collected_image", "collected_video"):
            # 真实素材由 kivi-material 采集归档；这里只登记已有 research 文件，绝不生成顶替
            res = wd / "assets" / "research"
            exts = (".mp4", ".webm", ".mov", ".m4v") if kind == "collected_video" else (".jpg", ".jpeg", ".png", ".webp")
            found = []
            if res.is_dir():
                found = [p for p in sorted(res.rglob("*")) if p.suffix.lower() in exts]
            for p in found[:6]:
                generated.append({"kind": kind, "id": p.stem, "path": str(p.relative_to(wd)).replace("\\", "/"),
                                  "source": "collected"})
            if not found and item.get("required") is not False:
                missing.append({"id": item.get("id"), "kind": kind})

    # 真实素材必填项缺失：不静默生成兜底，交回 kivi-material 采集
    if missing:
        desc = ", ".join("%s(%s)" % (x.get("id"), x.get("kind")) for x in missing)
        _cli.fail(_cli.NEED_USER,
                  "缺少必填真实素材：%s；按 skills/kivi-material 采集并归档到 assets/research/<批次>/ 后重跑（gen_assets 不会用生成图顶替 collected_*）" % desc)

    # 生成素材占比上限（若 generation_policy.limits 写了 ≤N% / 不超过 N%）
    limits = str((tpl.get("generation_policy") or {}).get("limits") or "")
    m = re.search(r"(?:≤|<=|不超过|上限)\s*(\d{1,3})\s*%", limits)
    if m and scenes:
        total_media = 0
        gen_media = 0
        for sc in scenes:
            for md in (sc.get("media") or []):
                if isinstance(md, dict):
                    total_media += 1
                    if str(md.get("kind") or "").startswith("generated_"):
                        gen_media += 1
        if total_media and gen_media / total_media > int(m.group(1)) / 100.0:
            _cli.fail(_cli.NEED_USER,
                      "生成素材占比 %d/%d=%.0f%% 超过模板上限 %s%%；按 material_brief 补采真实截图/图片或减少生成镜头" % (
                          gen_media, total_media, 100.0 * gen_media / total_media, m.group(1)))

    manifest_out = {"generated_at": now_iso(), "template_id": tpl.get("template_id") or tpl.get("id") or "",
                    "assets": generated}
    write_json(out_root / "manifest.json", manifest_out)
    print("已生成/登记素材：%d 项 -> %s" % (len(generated), out_root / "manifest.json"))
    _cli.report(generated=len(generated), manifest=str(out_root / "manifest.json"),
                kinds=sorted(set(x["kind"] for x in generated)))


if __name__ == "__main__":
    _cli.run(main)
