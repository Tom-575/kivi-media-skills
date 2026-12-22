"""把 design/storyboard.json 编译成 garden-skills（motion-showreel）工程。

  python scripts/design/compile_garden.py --workdir <wd> [--force]

产出 <wd>/package/garden/：index.html（window.render(t) 纯时间函数）、timeline.js、
motion.js（复制上游确定性助手）、assets/（媒体与 logo 拷贝）、audio/（配音拷贝）。
不写死品牌与内容：颜色/字体取品牌包 theme，文案取 storyboard content，素材取 media[]。
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import media_seconds, normalize_text, read_json, read_text  # noqa: E402
from core import variables  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
STARTER = SKILL_ROOT / "engines" / "garden-skills" / "upstream" / "skills" / "motion-showreel" / "assets" / "starter"
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")


def _ffmpeg():
    for cand in (SKILL_ROOT / "ffmpeg.exe", shutil.which("ffmpeg")):
        if cand and Path(cand).is_file():
            return str(cand)
    return "ffmpeg"


def _scene_starts(wd, scenes, total):
    """按 atKey 在文案中的位置估场景起点；找不到就均匀分布。"""
    copy = normalize_text(read_text(wd / "copy.txt"))
    raw = []
    for i, sc in enumerate(scenes):
        key = normalize_text(sc.get("atKey") or "")
        pos = copy.find(key) if (copy and key) else -1
        raw.append(pos / len(copy) * total if pos >= 0 else None)
    if all(x is None for x in raw):
        raw = [i * total / max(len(scenes), 1) for i in range(len(scenes))]
    starts, prev = [], -1.0
    for i, x in enumerate(raw):
        t = (i * total / len(scenes)) if x is None else x
        t = max(t, prev + 0.6, 0.0)
        starts.append(round(t, 2))
        prev = t
    return starts


def _brand_tokens(ctx):
    tok = ctx.get("brand.tokens") if isinstance(ctx.get("brand.tokens"), dict) else {}
    bg = tok.get("bg") or tok.get("background") or "#111111"
    ink = tok.get("ink") or tok.get("text") or "#ffffff"
    accent = tok.get("accent") or tok.get("primary") or "#ff4a1c"
    accent2 = tok.get("accent2") or tok.get("secondary") or accent
    fonts = ctx.get("brand.fonts") if isinstance(ctx.get("brand.fonts"), dict) else {}
    title_font = fonts.get("title") or "sans-serif"
    body_font = fonts.get("body") or title_font
    return {"bg": bg, "ink": ink, "accent": accent, "accent2": accent2,
            "titleFont": title_font, "bodyFont": body_font}


def _copy_media(wd, pdir, scenes, force=False):
    """拷贝媒体到工程 assets/，视频抽首帧当静图（Canvas 逐帧确定性要求）。"""
    assets = pdir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    out = {}
    ff = _ffmpeg()
    for i, sc in enumerate(scenes):
        for j, m in enumerate(sc.get("media") or []):
            raw = m.get("path")
            if not raw:
                continue
            src = Path(raw) if Path(raw).is_absolute() else wd / raw
            if not src.is_file():
                continue
            suffix = src.suffix.lower()
            name = "s%02d-%d%s" % (i + 1, j, suffix if suffix not in VIDEO_EXT else ".jpg")
            dst = assets / name
            if suffix in VIDEO_EXT:
                if not dst.is_file() or force:
                    r = subprocess.run([ff, "-y", "-ss", "0", "-i", str(src), "-frames:v", "1", str(dst)],
                                       capture_output=True)
                    if r.returncode != 0 or not dst.is_file():
                        continue
            elif not dst.is_file() or force:
                shutil.copyfile(src, dst)
            out["s%02d-%d" % (i + 1, j)] = "assets/" + name
    return out


def _copy_logo(ctx, pdir):
    bdir = ctx.get("brand.dir")
    if not bdir:
        return ""
    for cand in (ctx.get("brand.logo_light"), ctx.get("brand.logo"), ctx.get("brand.logo_dark")):
        if not cand:
            continue
        src = Path(bdir) / str(cand)
        if src.is_file():
            dst = pdir / "assets" / ("logo" + src.suffix.lower())
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            return "assets/" + dst.name
    return ""


def compile_project(wd, force=False):
    wd = Path(wd).expanduser().resolve()
    sb_path = wd / "design" / "storyboard.json"
    if not sb_path.is_file():
        _cli.fail(_cli.NEED_USER, "缺少 design/storyboard.json")
    sb = read_json(sb_path, {}) or {}
    scenes = sb.get("scenes") or []
    if not scenes:
        _cli.fail(_cli.NEED_USER, "storyboard.scenes 为空")
    pdir = wd / "package" / "garden"
    if (pdir / "index.html").is_file() and not force:
        return {"ok": True, "skipped": True, "project_dir": str(pdir), "reason": "已存在工程（--force 覆盖）"}
    meta = sb.get("meta") or {}
    audio = next((p for p in (wd / "out" / "merged.wav", wd / "out" / "voice.wav") if p.is_file()), None)
    total = media_seconds(str(audio)) if audio else float(meta.get("duration") or meta.get("duration_target") or 0)
    if not total or total <= 0:
        total = max(6.0, len(scenes) * 3.0)
    starts = _scene_starts(wd, scenes, total)
    last = starts[-1]
    if total - last < 1.5:
        total = round(last + 1.5, 2)

    st = read_json(wd / "design" / "style-template.json", {}) or {}
    brand_dir = ((st.get("brand") or {}).get("dir") or "")
    ctx = variables.build_context(wd, brand_dir or None)
    tok = _brand_tokens(ctx)

    pdir.mkdir(parents=True, exist_ok=True)
    for fn in ("motion.js", "preview.js"):
        src = STARTER / fn
        if src.is_file():
            shutil.copyfile(src, pdir / fn)
    media_map = _copy_media(wd, pdir, scenes, force=force)
    logo = _copy_logo(ctx, pdir)
    if audio:
        (pdir / "audio").mkdir(parents=True, exist_ok=True)
        dst = pdir / "audio" / "voice.wav"
        if audio.resolve() != dst.resolve():
            shutil.copyfile(audio, dst)

    shots, data, images = [], [], []
    for i, sc in enumerate(scenes):
        t0 = starts[i]
        t1 = starts[i + 1] if i + 1 < len(scenes) else total
        sid = sc.get("id") or "s%02d" % (i + 1)
        shots.append({"id": sid, "t0": t0, "t1": round(t1, 2)})
        content = sc.get("content") or {}
        media = []
        for j, m in enumerate(sc.get("media") or []):
            key = "s%02d-%d" % (i + 1, j)
            if key in media_map:
                media.append({"src": media_map[key], "role": m.get("role") or "background",
                              "kind": m.get("kind") or m.get("type") or "image"})
                if media_map[key] not in images:
                    images.append(media_map[key])
        beats = []
        for k, bt in enumerate(sc.get("beats") or []):
            if not isinstance(bt, dict):
                continue
            trig = bt.get("at") if isinstance(bt.get("at"), (int, float)) else None
            if trig is None:
                m = re.search(r"(\d+(?:\.\d+)?)", str(bt.get("trigger") or bt.get("atKey") or ""))
                trig = float(m.group(1)) if m and ("@" in str(bt.get("trigger") or "") or str(bt.get("trigger") or "").startswith("+")) else None
            at = trig if trig is not None else (0.0 if k == 0 else round(0.15 + (k - 1) * 0.35, 2))
            beats.append({"layer": bt.get("layer") or "overlay", "primitive": bt.get("primitive") or "pop",
                          "ease": bt.get("ease") or "out", "duration": float(bt.get("duration") or 0.5),
                          "target": bt.get("target") or bt.get("element") or "", "at": at})
        data.append({
            "id": sid, "type": sc.get("type") or "title",
            "title": content.get("title") or content.get("heading") or content.get("text") or content.get("quote") or "",
            "subtitle": content.get("subtitle") or content.get("caption") or content.get("desc") or "",
            "number": content.get("number") or content.get("value") or "",
            "bullets": content.get("bullets") or content.get("items") or [],
            "media": media, "beats": beats,
        })
    if logo and logo not in images:
        images.append(logo)

    (pdir / "timeline.js").write_text(
        "// timeline.js — 由 scripts/design/compile_garden.py 生成\n"
        "export const BPM = 120;\nexport const BEAT = 60 / BPM;\nexport const BAR = BEAT * 4;\n"
        "export const b = n => n * BEAT;\nexport const revealOn = (hit, dur, reveal = 0) => hit - reveal * dur;\n"
        "export const DUR = %s;\nexport const SHOTS = %s;\nexport const CUES = [];\nexport const HOLDS = [];\nexport const DROPS = [];\n"
        % (json.dumps(total), json.dumps(shots, ensure_ascii=False)), encoding="utf-8")

    html = INDEX_TEMPLATE
    repl = {
        "__TITLE__": str(meta.get("title") or sb.get("title") or "video"),
        "__FPS__": str(int(float(meta.get("fps") or 30))),
        "__DATA__": json.dumps(data, ensure_ascii=False),
        "__IMAGES__": json.dumps(images, ensure_ascii=False),
        "__LOGO__": json.dumps(logo),
        "__TOKENS__": json.dumps(tok, ensure_ascii=False),
    }
    for k, v in repl.items():
        html = html.replace(k, v)
    (pdir / "index.html").write_text(html, encoding="utf-8")
    return {"ok": True, "project_dir": str(pdir), "duration_s": total, "scenes": len(scenes),
            "images": len(images), "audio": str(audio) if audio else ""}


INDEX_TEMPLATE = r"""<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>__TITLE__</title>
<style>html,body{margin:0;background:#000;overflow:hidden}canvas{display:block}</style>
</head>
<body>
<canvas id="c"></canvas>
<script type="module" src="./preview.js"></script>
<script type="module">
import { DUR, SHOTS } from './timeline.js';
import { seg, lerp, ease, spring, stageSize, setupCanvas, loadFonts } from './motion.js';

const { W, H } = stageSize();
const ctx = setupCanvas(document.getElementById('c'), W, H);
const TOK = __TOKENS__;
const DATA = __DATA__;
const LOGO_SRC = __LOGO__;
const IMGS = {};
for (const src of __IMAGES__) {
  IMGS[src] = await new Promise(res => {
    const im = new Image();
    im.onload = () => res(im);
    im.onerror = () => res(null);
    im.src = './' + src;
  });
}
const SHOT = id => SHOTS.find(s => s.id === id) || { t0: 0, t1: DUR };
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const easeOut = k => ease.outCubic(clamp(k));
const font = (px, weight = 800, fam = TOK.titleFont) => `${weight} ${px}px ${fam}, "Noto Sans SC", sans-serif`;

function cover(im, zoom, ox, oy) {
  if (!im) return;
  const ir = im.width / im.height, sr = W / H;
  let dw = W, dh = H;
  if (ir > sr) { dh = H; dw = H * ir; } else { dw = W; dh = W / ir; }
  dw *= zoom; dh *= zoom;
  const x = (W - dw) / 2 + ox, y = (H - dh) / 2 + oy;
  ctx.drawImage(im, x, y, dw, dh);
}

function wrap(text, maxW, px, weight, fam) {
  ctx.font = font(px, weight, fam);
  const lines = [];
  for (const para of String(text).split('\n')) {
    let line = '';
    for (const ch of para) {
      if (ctx.measureText(line + ch).width > maxW && line) { lines.push(line); line = ch; }
      else line += ch;
    }
    if (line) lines.push(line);
  }
  return lines;
}

function drawText(text, x, y, px, weight, color, alpha, slide, maxW, fam) {
  if (!text || alpha <= 0) return;
  const lines = wrap(text, maxW || W * 0.8, px, weight, fam || TOK.bodyFont);
  ctx.save();
  ctx.globalAlpha = clamp(alpha);
  ctx.fillStyle = color;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = font(px, weight, fam || TOK.bodyFont);
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = px * 0.18;
  const lh = px * 1.22, total = lines.length * lh;
  lines.forEach((ln, i) => ctx.fillText(ln, x, y - total / 2 + lh * (i + 0.5) + (slide || 0)));
  ctx.restore();
}

window.DUR = DUR;
window.render = t => {
  const sc = SHOTS.find(s => t >= s.t0 && t < s.t1) || SHOTS[SHOTS.length - 1];
  const d = DATA.find(x => x.id === sc.id) || DATA[0];
  const p = clamp((t - sc.t0) / Math.max(sc.t1 - sc.t0, 0.01));
  const local = t - sc.t0;
  const beats = d.beats || [];
  const mediaBeat = beats.find(b => b.layer === 'media') || {};
  const prim = mediaBeat.primitive || 'kenburns';
  const zoom = prim === 'pan' ? 1.08 : (prim === 'punch-in' ? lerp(1.02, 1.16, easeOut(p)) : lerp(1.04, 1.14, p));
  const panX = prim === 'pan' ? lerp(-W * 0.04, W * 0.04, p) : 0;

  ctx.save();
  ctx.fillStyle = TOK.bg;
  ctx.fillRect(0, 0, W, H);
  const bg = (d.media || []).find(m => m.role === 'background') || (d.media || [])[0];
  if (bg) cover(IMGS[bg.src], zoom, panX, 0);

  // 叙事元素：按 beats 依次入场（不画大卡片，只描边/阴影文字与数字）
  const titleIn = beats.find(b => b.target === 'title' || b.layer === 'main') || beats[0] || {};
  const k1 = easeOut(seg(local, titleIn.at || 0.05, (titleIn.at || 0.05) + (titleIn.duration || 0.5)));
  const k2 = spring(local - ((beats[1] || titleIn).at || 0.35), { freq: 2.6, damp: 0.72 });
  const slide = (1 - k1) * H * 0.04;
  if (d.type === 'bigNumber' && d.number) {
    drawText(String(d.number), W / 2, H * 0.46, Math.min(W, H) * 0.22, 900, TOK.accent, k1, slide, W * 0.9);
    drawText(d.title, W / 2, H * 0.72, Math.min(W, H) * 0.055, 800, TOK.ink, clamp(k2), 0, W * 0.85);
  } else if (d.type === 'quote') {
    drawText(d.title || d.subtitle, W / 2, H * 0.48, Math.min(W, H) * 0.062, 800, TOK.ink, k1, slide, W * 0.82);
  } else if ((d.type === 'bulletList' || d.type === 'checklist') && (d.bullets || []).length) {
    drawText(d.title, W / 2, H * 0.2, Math.min(W, H) * 0.06, 800, TOK.ink, k1, slide, W * 0.86);
    (d.bullets || []).slice(0, 6).forEach((b, i) => {
      const txt = typeof b === 'string' ? b : (b.text || b.title || JSON.stringify(b));
      const ki = easeOut(seg(local, 0.25 + i * 0.22, 0.25 + i * 0.22 + 0.45));
      drawText('· ' + txt, W / 2, H * 0.32 + i * Math.min(H * 0.09, 64), Math.min(W, H) * 0.044, 700,
               TOK.ink, ki, (1 - ki) * 18, W * 0.8);
    });
  } else {
    drawText(d.title, W / 2, H * 0.44, Math.min(W, H) * 0.07, 900, TOK.ink, k1, slide, W * 0.84);
    drawText(d.subtitle, W / 2, H * 0.58, Math.min(W, H) * 0.04, 700, TOK.accent, clamp(k2), 0, W * 0.8);
  }

  // 品牌位：左上角 logo（常驻，不参与动画）
  const logo = LOGO_SRC ? IMGS[LOGO_SRC] : null;
  if (logo) {
    const lh = H * 0.055, lw = lh * (logo.width / logo.height);
    ctx.globalAlpha = 0.92;
    ctx.drawImage(logo, W * 0.035, H * 0.04, lw, lh);
    ctx.globalAlpha = 1;
  }
  // 素材/切点入场轻推：场景开头 0.18s 从 1.03 收到 1.0，避免硬切
  const enter = 1 + (1 - easeOut(seg(local, 0, 0.18))) * 0.03;
  if (enter > 1.001) {
    ctx.fillStyle = 'rgba(0,0,0,' + (enter - 1).toFixed(3) + ')';
    ctx.fillRect(0, 0, W, H);
  }
  ctx.restore();
};

await loadFonts([]);
window.render(0);
window.READY = true;
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    res = compile_project(a.workdir, force=a.force)
    _cli.report(**res)
    if res.get("skipped"):
        print("garden 工程已存在，跳过编译：%s" % res["project_dir"])
    else:
        print("garden 工程已编译：%s（%s 场，%ss，%s 张图）" % (
            res["project_dir"], res["scenes"], res["duration_s"], res["images"]))


if __name__ == "__main__":
    _cli.run(main)
