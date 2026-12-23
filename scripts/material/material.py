"""素材层：把发现层给的线索级联抓成素材包。

  python scripts/material/material.py collect <日报链接|事件链接|关键词|原文URL> --workdir <wd> [--style <模板id|style-template.json>]
  python scripts/material/material.py collect --provider seeds --seeds seeds.json --workdir <wd>
  python scripts/material/material.py providers
  python scripts/material/material.py list --workdir <wd>

发现层 provider 在 scripts/material/providers/，内置 aihot，可按同一契约增加 last30days、agent-reach 等。
素材层读风格模板（workdir/design/style-template.json 或 --style）生成采集 brief，按 brief 过滤、去重、排序并记录覆盖缺口。
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from _util import now_iso, read_json, write_json  # noqa: E402
import providers  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
VID_EXT = (".mp4", ".webm", ".mov", ".m4v", ".m3u8")
SKIP_WORDS = ("logo", "icon", "favicon", "sprite", "avatar", "emoji", "placeholder", "spinner", "blank.")
SKIP_HOSTS = ("t.me", "facebook.com", "instagram.com", "linkedin.com",
              "weibo.com", "xiaohongshu.com", "douyin.com", "zhihu.com")
TEMPLATES_DIR = SKILL_ROOT / "templates"
DEFAULT_MIN_SIDE = 400
CASCADE_HINTS = ("github.com", "youtube.com/watch", "youtu.be/", "youtube.com/embed", "player.vimeo.com",
                 "bilibili.com/video", "arxiv.org/", "docs.", "developer.", "platform.", "huggingface.co",
                 "blog.google", "openai.com/index", "/demo", "/video", "/watch", "/features", "x.com/", "twitter.com/")
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "x.com", "twitter.com", "bilibili.com",
               "tiktok.com", "instagram.com", "facebook.com", "twitch.tv")
MAX_PAGES_DEFAULT = 5
MAX_IMAGES_PAGE = 18
MAX_VIDEOS_PAGE = 4
HASHES = set()


def fetch(url, timeout=20, max_bytes=6 * 1024 * 1024, referer="", deadline=None):
    import time
    headers = {"User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    end = time.time() + (deadline or timeout * 2)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        chunks, total = [], 0
        while total <= max_bytes and time.time() < end:
            chunk = r.read(65536)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        raw = b"".join(chunks)[:max_bytes]
        if raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        return raw, r.headers.get("Content-Type", ""), r.geturl()


def decode(raw, ctype=""):
    for enc in (re.search(r"charset=([\w-]+)", ctype or ""), None, "utf-8", "gb18030"):
        name = enc.group(1) if hasattr(enc, "group") else enc
        try:
            return raw.decode(name or "utf-8", "replace")
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def clean_url(u, base):
    if not u:
        return ""
    u = u.strip().replace("&amp;", "&").strip("\"'")
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("data:") or u.startswith("javascript:") or u.startswith("#"):
        return ""
    return urllib.parse.urljoin(base, u)


def looks_media(u, exts):
    path = urllib.parse.urlparse(u).path.lower()
    return path.endswith(exts) or any(e in path for e in exts)


def extract_text(html):
    """从 HTML 提取标题、摘要与正文纯文本（文章/HTML/文本都算素材）。"""
    import html as html_lib
    title = ""
    m = (re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:title|twitter:title)["\'][^>]+content=["\']([^"\']+)', html, re.I)
         or re.search(r'<title[^>]*>(.*?)</title>', html, re.I | re.S))
    if m:
        title = html_lib.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    desc = ""
    m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]+content=["\']([^"\']+)', html, re.I)
    if m:
        desc = html_lib.unescape(m.group(1)).strip()
    body = re.sub(r"<(script|style|noscript|svg|template)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    body = re.sub(r"<br\s*/?>|</p>|</div>|</h[1-6]>|</li>|</tr>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html_lib.unescape(body)
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n", body).strip()
    text = "\n".join(x for x in (title, desc, body) if x).strip()
    return {"title": title, "description": desc, "text": text}


def extract_page(html, base):
    images, videos, links, embeds = [], [], [], []
    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image|og:video:image|video:thumbnail_loc)["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']'):
        images += re.findall(pat, html, re.I)
    # 先解 JS/JSON 里的转义斜杠，否则大量 .mp4/.m3u8 会被漏掉
    unescaped = html.replace("\\/", "/").replace("\\u002F", "/").replace("\\u0026", "&")
    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:video(?::url)?|twitter:player:stream|video:url)["\'][^>]+content=["\']([^"\']+)',
                r'<video[^>]+(?:src|data-src|data-video-src)=["\']([^"\']+)',
                r'<source[^>]+(?:src|data-src)=["\']([^"\']+)',
                r'"(?:contentUrl|video_url|videoUrl|playbackUrl|playback_url|hlsUrl|hls_url|dashUrl|mp4Url|file)"\s*:\s*"([^"]+)"'):
        videos += re.findall(pat, unescaped, re.I)
    videos += re.findall(r'https?://[^"\'\s<>\\]+?\.(?:mp4|webm|mov|m4v|m3u8)(?:\?[^"\'\s<>\\]*)?', unescaped, re.I)
    # 嵌入播放器：交给 yt-dlp 解析（YouTube/Vimeo/X 等）
    for pat in (r'<iframe[^>]+src=["\']([^"\']+)', r'https?://(?:www\.)?(?:youtube\.com/embed/|player\.vimeo\.com/video/|x\.com/|twitter\.com/)[^"\'\s<>]+'):
        for u in re.findall(pat, unescaped, re.I):
            u = clean_url(u, base)
            if any(h in u.lower() for h in ("youtube.com/embed", "youtu.be", "youtube.com/watch", "vimeo.com", "x.com/", "twitter.com/")):
                embeds.append(u)
    for pat in (r'<img[^>]+(?:data-src|data-original|data-lazy-src|src)=["\']([^"\']+)',):
        images += re.findall(pat, html, re.I)
    for m in re.findall(r'(?:srcset)=["\']([^"\']+)', html, re.I):
        parts = [x.strip().split() for x in m.split(',') if x.strip()]
        parts.sort(key=lambda x: int(re.sub(r'\D', '', x[1])) if len(x) > 1 and re.sub(r'\D', '', x[1]) else 0)
        if parts:
            images.append(parts[-1][0])
    for href in re.findall(r'<a[^>]+href=["\']([^"\']+)', html, re.I):
        links.append(clean_url(href, base))

    def norm(items, exts, limit):
        out, seen = [], set()
        for it in items:
            u = clean_url(it.split(",")[0].strip().split(" ")[0], base)
            if not u or u in seen:
                continue
            low = u.lower()
            if not looks_media(low, exts) and not any(k in low for k in ("image", "cdn", "media", "upload", "photo", "assets", "video", "stream", "hls")):
                continue
            if any(w in low for w in SKIP_WORDS):
                continue
            seen.add(u)
            out.append(u)
            if len(out) >= limit:
                break
        return out

    return {"images": norm(images, IMG_EXT, MAX_IMAGES_PAGE),
            "videos": norm(videos, VID_EXT, MAX_VIDEOS_PAGE),
            "embeds": list(dict.fromkeys(embeds))[:MAX_VIDEOS_PAGE],
            "links": list(dict.fromkeys(l for l in links if l.startswith("http")))}


def filename_for(url, kind):
    path = urllib.parse.urlparse(url).path
    name = os.path.basename(path) or (kind + ".bin")
    name = re.sub(r"[^\w.\-]+", "_", name)[:80]
    if "." not in name:
        name += ".jpg" if kind == "image" else ".mp4"
    return name


def probe_image(raw):
    """读图片尺寸与是否动图；解不开返回 None。"""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        return {"width": im.width, "height": im.height, "format": im.format or "",
                "animated": bool(getattr(im, "is_animated", False)) or (im.format == "GIF")}
    except Exception:
        return None


def asset_key(name):
    """去掉哈希前缀与尺寸后缀，用于同图不同分辨率的去重。"""
    s = re.sub(r"^(?:[0-9a-f]{8}-)+", "", name.lower())
    s = re.sub(r"[._-](?:width|height|format|q)[-_]?[0-9a-z]+", "", s)
    return re.sub(r"\.[a-z0-9]+$", "", s)


def save_asset(url, dest_dir, kind, referer="", max_bytes=15 * 1024 * 1024, deadline=25, min_side=0):
    try:
        raw, ctype, _ = fetch(url, timeout=20, max_bytes=max_bytes, referer=referer, deadline=deadline)
    except Exception:
        return None
    if not raw or len(raw) < 2048:
        return None
    if kind == "image" and "svg" in (ctype or ""):
        return None
    h = hashlib.sha256(raw).hexdigest()
    if h in HASHES:
        return None
    info = {}
    if kind == "image":
        info = probe_image(raw)
        if not info:
            return None
        if min_side and min(info["width"], info["height"]) < min_side:
            return None
    HASHES.add(h)
    dest_dir.mkdir(parents=True, exist_ok=True)
    p = dest_dir / ("%s-%s" % (h[:8], filename_for(url, kind)))
    p.write_bytes(raw)
    out = {"path": str(p), "url": url, "sha256": h[:16], "bytes": len(raw)}
    out.update(info)
    return out


def latest_template(tid):
    base, _, ver = tid.partition("@")
    parts = base.split("/")
    if len(parts) != 2:
        return None
    files = sorted((TEMPLATES_DIR / parts[0] / parts[1]).glob("v*.json"),
                   key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if ver:
        files = [p for p in files if p.stem == ver]
    return read_json(files[-1], {}) if files else None


def moving_target(text):
    t = text or ""
    cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    m = re.search(r"([一二三四五六七八九\d]+)\s*成", t)
    if m:
        n = cn.get(m.group(1)) or (int(m.group(1)) if m.group(1).isdigit() else 0)
        if n:
            return round(n / 10.0, 2)
    m = re.search(r"(\d+)\s*%", t)
    if m:
        return round(int(m.group(1)) / 100.0, 2)
    if any(k in t for k in ("多数", "以上", "为主")):
        return 0.6
    return 0.0


def load_brief(wd, style_arg, min_side_arg):
    """从风格模板（--style 或 workdir/design/style-template.json）生成采集 brief。"""
    data = None
    source = "none"
    if style_arg:
        p = Path(style_arg).expanduser()
        if p.is_file():
            data = read_json(p, {}) or {}
            source = str(p)
        else:
            data = latest_template(style_arg)
            if not data:
                _cli.fail(_cli.USAGE, "找不到风格模板：%s（模板 id 或 style-template.json 路径）" % style_arg)
            source = style_arg
    else:
        cand = wd / "design" / "style-template.json"
        if cand.is_file():
            data = read_json(cand, {}) or {}
            source = str(cand)
    meta = read_json(wd / "meta.json", {}) or {}
    aspect = ((data or {}).get("source") or {}).get("aspect") or meta.get("aspect") or "16:9"
    orientation = "portrait" if aspect in ("9:16", "3:4", "4:5") else "landscape"
    ms = (data or {}).get("material_strategy") or {}
    gp = (data or {}).get("generation_policy") or {}
    mb = (data or {}).get("material_brief") or {}
    min_side = min_side_arg if min_side_arg >= 0 else DEFAULT_MIN_SIDE
    if min_side_arg < 0:
        m = re.search(r"短边\s*(?:≥|>=|＞=|>)\s*(\d+)", ((mb.get("image") or {}).get("standard") or ""))
        if m:
            min_side = int(m.group(1))
    brief = {
        "style": (data or {}).get("template_id") or (data or {}).get("id") or "",
        "style_source": source,
        "aspect": aspect,
        "orientation": orientation,
        "min_short_side": min_side,
        "moving_target": moving_target(ms.get("moving_ratio") or ""),
        "moving_ratio_note": ms.get("moving_ratio") or "",
        "material_types": ms.get("types") or [],
        "static_to_motion": ms.get("static_to_motion") or "",
        "crop_mode": ms.get("crop_mode") or "",
        "generation_allowed": gp.get("allowed") or [],
        "generation_limits": gp.get("limits") or "",
        "material_brief": mb,
    }
    return brief


def find_browser():
    cands = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome") or "", shutil.which("msedge") or "",
    ]
    for c in cands:
        if c and Path(c).is_file():
            return c
    return ""


def _chrome_profiles(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    social = any(h in host for h in ("weibo.com", "xiaohongshu.com", "douyin.com", "x.com", "twitter.com",
                                     "reddit.com", "instagram.com", "facebook.com", "zhihu.com"))
    prof = os.environ.get("KIVI_CHROME_PROFILE", "").strip()
    if not prof:
        cand = SKILL_ROOT / "vendor" / "agent-reach" / "home" / ".agent-reach" / "browser" / "profile"
        if cand.is_dir():
            prof = str(cand)
    out = []
    if social and prof and Path(prof).is_dir():
        out.append(prof)
    out.append(None)
    return out


def _screenshot_once(exe, url, out_path, profile=None):
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
               "--window-size=1440,900", "--virtual-time-budget=12000",
               "--run-all-compositor-stages-before-draw",
               "--screenshot=%s" % out_path, url]
        if profile:
            cmd.insert(1, "--user-data-dir=%s" % profile)
        subprocess.run(cmd, capture_output=True, timeout=60)
        if not (out_path.is_file() and out_path.stat().st_size > 2048):
            return False
        try:
            from PIL import Image
            im = Image.open(out_path).convert("L").resize((32, 32))
            px = list(im.getdata())
            mean = sum(px) / len(px)
            var = sum((v - mean) ** 2 for v in px) / len(px)
            if var < 6 or len(set(px)) < 6:
                out_path.unlink(missing_ok=True)
                return False
        except Exception:
            pass
        return True
    except Exception:
        return False


def screenshot(url, out_path):
    exe = find_browser()
    if not exe:
        return False
    for prof in _chrome_profiles(url):
        if _screenshot_once(exe, url, out_path, prof):
            return True
    return False


def slug(text, fallback):
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", (text or "").strip()).strip("-").lower()
    return s[:40] or fallback


def rank_asset(asset, brief):
    w, h = asset.get("width") or 0, asset.get("height") or 0
    score = float(w * h)
    if brief.get("orientation") == "landscape" and w >= h:
        score *= 1.25
    if brief.get("orientation") == "portrait" and h > w:
        score *= 1.25
    if asset.get("animated"):
        score *= 1.5
    if asset.get("depth", 0) == 0:
        score *= 1.2
    return score


def dedupe_assets(assets, brief):
    """同名不同分辨率保留分最高的一张，其余文件删除。"""
    best = {}
    for a in assets:
        k = asset_key(Path(a["path"]).name)
        cur = best.get(k)
        if cur is None or rank_asset(a, brief) > rank_asset(cur, brief):
            if cur is not None:
                Path(cur["path"]).unlink(missing_ok=True)
            best[k] = a
        else:
            Path(a["path"]).unlink(missing_ok=True)
    return list(best.values())


def prune_assets(assets, brief, limit):
    assets.sort(key=lambda a: rank_asset(a, brief), reverse=True)
    for a in assets[limit:]:
        Path(a["path"]).unlink(missing_ok=True)
    return assets[:limit]


def coverage_of(meta, brief):
    images = meta.get("images") or []
    videos = meta.get("videos") or []
    shots = meta.get("screenshots") or []
    texts = meta.get("texts") or []
    animated = sum(1 for a in images if a.get("animated"))
    moving = animated + len(videos)
    total = len(images) + len(videos)
    ratio = round(moving / total, 2) if total else 0.0
    target = brief.get("moving_target") or 0.0
    gaps = []
    if not (images or videos or shots or texts):
        gaps.append("无可用素材：原文抓不到（登录墙/风控/无原文链接），需人工补截图或换来源")
    elif total == 0 and shots:
        gaps.append("只有整页截图，没有单图/视频：需从截图裁切或换来源补图")
    video_std = (((brief.get("material_brief") or {}).get("video") or {}).get("standard") or "").strip()
    if video_std and video_std not in ("无", "不要求") and moving == 0:
        gaps.append("模板要求视频/动图但未采到动态素材：需补录屏或视频")
    if target and total and ratio < target:
        gaps.append("动态素材占比 %.0f%% 低于模板目标 %.0f%%：需补录屏/视频/动图，或给静图设计推拉动效" % (ratio * 100, target * 100))
    return {"images": len(images), "videos": len(videos), "screenshots": len(shots),
            "texts": len(texts), "animated_images": animated, "moving_ratio": ratio, "moving_target": target,
            "meets_moving_target": (not target) or ratio >= target, "gaps": gaps}


def extract_video_frames(video_path, out_dir, stem, n=3):
    """从下载的视频里抽 n 帧作为可用静图，解决视频无法直接进渲染器的问题。"""
    try:
        import imageio_ffmpeg
        from PIL import Image
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        r = subprocess.run([ff, "-i", str(video_path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
        if not m:
            return []
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        out = []
        for i in range(n):
            t = max(0.2, dur * (i + 1) / (n + 1))
            dst = out_dir / ("%s-frame-%02d.jpg" % (stem, i + 1))
            subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-ss", "%.2f" % t, "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(dst)], capture_output=True)
            if dst.is_file() and dst.stat().st_size > 1024:
                im = Image.open(dst)
                out.append({"path": str(dst), "width": im.width, "height": im.height, "format": "JPEG", "animated": False, "from_video": True})
        return out
    except Exception:
        return []


def _ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _video_info(path):
    """用 ffmpeg 输出解析视频宽高与时长，失败返回空。"""
    try:
        r = subprocess.run([_ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        txt = (r.stderr or "") + (r.stdout or "")
        m = re.search(r",\s*(\d{2,5})x(\d{2,5})[,\s]", txt)
        d = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", txt)
        out = {}
        if m:
            out["width"], out["height"] = int(m.group(1)), int(m.group(2))
        if d:
            out["duration_s"] = round(int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)), 2)
        return out
    except Exception:
        return {}


def save_video_with_ytdlp(url, dest_dir, stem="video", max_mb=80, query=False):
    """用 yt-dlp 下载 YouTube/Vimeo/X/Twitter/B站/直链/HLS 等视频；失败返回 None。"""
    try:
        import yt_dlp
    except Exception:
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "outtmpl": str(dest_dir / (stem + ".%(ext)s")),
        "format": "best[ext=mp4]/best[height<=1080]/best",
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "socket_timeout": 25, "retries": 1, "max_filesize": max_mb * 1024 * 1024,
        "merge_output_format": "mp4", "restrictfilenames": True, "windowsfilenames": True,
    }
    if query:
        opts.update({"default_search": "ytsearch", "max_downloads": 1, "playlistend": 1})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
        if isinstance(info, dict) and info.get("entries"):
            info = info["entries"][0]
        files = sorted(dest_dir.glob(stem + ".*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            return None
        p = files[0]
        if p.stat().st_size < 2048:
            p.unlink(missing_ok=True)
            return None
        out = {"path": str(p), "url": url, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()[:16],
               "bytes": p.stat().st_size, "animated": True, "format": p.suffix.lstrip(".").upper()}
        out.update(_video_info(p))
        if isinstance(info, dict):
            out["title"] = info.get("title") or ""
            out["webpage_url"] = info.get("webpage_url") or url
        return out
    except Exception:
        for p in dest_dir.glob(stem + ".*"):
            try:
                p.unlink()
            except Exception:
                pass
        return None


def add_video(meta, page, a, rel, args, images_dir, source_url, depth):
    if not a:
        return False
    a["path"] = rel(a["path"])
    a["from_page"] = source_url
    a["depth"] = depth
    meta["videos"].append(a)
    page["videos"] += 1
    if getattr(args, "video_frames", 0) > 0:
        stem = Path(a["path"]).stem
        for fr in extract_video_frames(Path(a["path"]), images_dir, stem, args.video_frames):
            fr["path"] = rel(fr["path"])
            fr["from_page"] = source_url
            fr["depth"] = depth
            meta["images"].append(fr)
    return True


def collect_item(seed, out_root, args, brief):
    idx = seed.get("_idx", 0)
    item_id = slug(seed.get("id") or "", "item-%02d" % idx)
    if item_id.startswith("item-") and not seed.get("id"):
        item_id = "%s-%s" % (item_id, hashlib.sha1((seed.get("original_url") or "").encode()).hexdigest()[:6])
    item_dir = out_root / item_id
    item_dir.mkdir(parents=True, exist_ok=True)
    images_dir, videos_dir, shots_dir = item_dir / "images", item_dir / "videos", item_dir / "screenshots"
    texts_dir = item_dir / "texts"
    texts_dir.mkdir(parents=True, exist_ok=True)
    base = out_root.parents[2]

    def rel(p):
        try:
            return str(Path(p).relative_to(base))
        except Exception:
            return str(p)
    meta = {
        "id": seed.get("id") or item_id,
        "title": seed.get("title") or "",
        "summary": seed.get("summary") or "",
        "provider": seed.get("provider") or "",
        "source_name": seed.get("source_name") or "",
        "original_url": seed.get("original_url") or "",
        "aihot_url": seed.get("aihot_url") or "",
        "story_public_id": seed.get("story_public_id") or "",
        "published_at": seed.get("published_at") or "",
        "author": seed.get("author") or "",
        "platform": seed.get("channel") or seed.get("provider") or "",
        "license_note": "仅作创作参考与评论引用，保留来源链；不得移除原作者水印",
        "collected_at": now_iso(),
        "reports": seed.get("reports") or [],
        "pages": [],
        "images": [],
        "videos": [],
        "screenshots": [],
        "texts": [],
    }
    seed_text = "\n".join(x for x in (seed.get("title"), seed.get("summary")) if x).strip()
    if seed_text:
        sp = texts_dir / "seed.txt"
        sp.write_text(seed_text + "\n", encoding="utf-8")
        meta["texts"].append({"path": rel(sp), "kind": "seed", "title": seed.get("title") or "",
                              "url": seed.get("original_url") or seed.get("aihot_url") or "", "chars": len(seed_text)})
    min_side = brief.get("min_short_side") or 0
    collect_cap = max(args.max_assets * 2, args.max_assets)
    queue = []
    if meta["original_url"]:
        queue.append((meta["original_url"], 0))
    elif meta["aihot_url"]:
        queue.append((meta["aihot_url"], 0))
    for u in seed.get("extra_links") or []:
        queue.append((u, 1))
    seen_pages = set()
    shot_tried = set()

    def take_shot(url):
        if not args.screenshots or not url or url in shot_tried or len(meta["screenshots"]) >= 2:
            return False
        shot_tried.add(url)
        shot = shots_dir / ("page-%02d.png" % (len(meta["screenshots"]) + 1))
        if screenshot(url, shot):
            meta["screenshots"].append({"path": rel(shot), "url": url, "fallback": True})
            return True
        return False

    # 社交媒体/Agent-Reach 结果里的图片、视频直链先直接下载，避免只依赖原文页面
    media_urls = seed.get("media_urls") or []
    if media_urls:
        page = {"url": "agent_reach:media", "depth": 0, "status": "ok", "images": 0, "videos": 0}
        ref = meta["original_url"]
        for u in media_urls:
            path_low = urllib.parse.urlparse(u).path.lower()
            if path_low.endswith(VID_EXT):
                if len(meta["videos"]) >= args.max_videos * 2:
                    continue
                a = save_asset(u, videos_dir, "video", referer=ref, max_bytes=40 * 1024 * 1024, deadline=35)
                if a:
                    a["path"] = rel(a["path"])
                    a["from_page"] = "agent_reach:media"
                    a["depth"] = 0
                    meta["videos"].append(a)
                    page["videos"] += 1
                    if getattr(args, "video_frames", 0) > 0:
                        stem = Path(a["path"]).stem
                        for fr in extract_video_frames(Path(a["path"]), images_dir, stem, args.video_frames):
                            fr["path"] = rel(fr["path"])
                            fr["from_page"] = "agent_reach:media"
                            fr["depth"] = 0
                            meta["images"].append(fr)
            else:
                if len(meta["images"]) >= collect_cap:
                    continue
                a = save_asset(u, images_dir, "image", referer=ref, max_bytes=12 * 1024 * 1024, min_side=min_side)
                if a:
                    a["path"] = rel(a["path"])
                    a["from_page"] = "agent_reach:media"
                    a["depth"] = 0
                    meta["images"].append(a)
                    page["images"] += 1
        meta["pages"].append(page)

    pages_done = 0
    max_pages = args.max_pages
    for url, depth in queue:
        if pages_done >= max_pages:
            break
        if not url or url in seen_pages:
            continue
        host = urllib.parse.urlparse(url).netloc.lower()
        if any(h in host for h in SKIP_HOSTS):
            if depth == 0 and not take_shot(url) and meta["aihot_url"]:
                take_shot(meta["aihot_url"])
            continue
        seen_pages.add(url)
        pages_done += 1
        page = {"url": url, "depth": depth, "status": "ok", "images": 0, "videos": 0}
        # 视频平台 / X / 直链视频：直接交给 yt-dlp，不依赖页面 HTML
        if any(h in host for h in VIDEO_HOSTS) or looks_media(url.lower(), VID_EXT):
            if len(meta["videos"]) < args.max_videos * 2:
                stem = "yt-%02d" % (len(meta["videos"]) + 1)
                a = save_video_with_ytdlp(url, videos_dir, stem)
                if add_video(meta, page, a, rel, args, images_dir, url, depth):
                    meta["pages"].append(page)
                    if any(h in host for h in ("youtube.com", "youtu.be", "vimeo.com")):
                        continue
        try:
            raw, ctype, final_url = fetch(url, timeout=25)
            if "html" not in (ctype or "").lower() and b"<html" not in raw[:2000].lower():
                page["status"] = "not_html"
                meta["pages"].append(page)
                continue
            html = decode(raw, ctype)
        except Exception as e:
            page["status"] = "failed: %s" % type(e).__name__
            meta["pages"].append(page)
            continue
        # 文章/HTML/纯文本也是素材：落盘正文与原始 HTML，供写稿、引用与核对
        try:
            tx = extract_text(html)
            if tx["text"]:
                n = len(meta["texts"]) + 1
                tp = texts_dir / ("page-%02d.txt" % n)
                hp = texts_dir / ("page-%02d.html" % n)
                tp.write_text(tx["text"] + "\n", encoding="utf-8")
                hp.write_text(html[:2_000_000], encoding="utf-8")
                meta["texts"].append({"path": rel(tp), "html_path": rel(hp), "url": final_url,
                                      "title": tx["title"], "description": tx["description"],
                                      "chars": len(tx["text"]), "kind": "article"})
                page["text_chars"] = len(tx["text"])
        except Exception:
            pass
        ex = extract_page(html, final_url)
        for u in ex["images"]:
            if len(meta["images"]) >= collect_cap:
                break
            a = save_asset(u, images_dir, "image", referer=final_url, max_bytes=12 * 1024 * 1024, min_side=min_side)
            if a:
                a["path"] = rel(a["path"])
                a["from_page"] = final_url
                a["depth"] = depth
                meta["images"].append(a)
                page["images"] += 1
        for u in ex["videos"]:
            if len(meta["videos"]) >= args.max_videos * 2:
                break
            a = None
            if looks_media(u.lower(), (".m3u8", ".mpd")):
                a = save_video_with_ytdlp(u, videos_dir, "hls-%02d" % (len(meta["videos"]) + 1))
            else:
                a = save_asset(u, videos_dir, "video", referer=final_url, max_bytes=60 * 1024 * 1024, deadline=45)
            if a:
                add_video(meta, page, a, rel, args, images_dir, final_url, depth)
        # iframe / 嵌入播放器：YouTube、Vimeo、X 等交给 yt-dlp
        for u in ex.get("embeds") or []:
            if len(meta["videos"]) >= args.max_videos * 2:
                break
            a = save_video_with_ytdlp(u, videos_dir, "embed-%02d" % (len(meta["videos"]) + 1))
            if a:
                add_video(meta, page, a, rel, args, images_dir, final_url, depth)
        if depth < args.depth:
            follow = [u for u in ex["links"] if any(h in u.lower() for h in CASCADE_HINTS)]
            # 优先产品/演示/视频页
            follow.sort(key=lambda u: 0 if any(k in u.lower() for k in ("demo", "video", "watch", "feature")) else 1)
            for u in follow[:4]:
                if u not in seen_pages:
                    queue.append((u, depth + 1))
        meta["pages"].append(page)

    # 官网/页面都没抓到视频时，用 yt-dlp 搜索补视频（默认 2 条，可用 --video-search 0 关闭）
    if not meta["videos"] and getattr(args, "video_search", 0) > 0:
        q = getattr(args, "search_query", "") or ((meta.get("title") or seed.get("title") or "") + " demo video")
        q = q.strip()
        if q:
            for i in range(args.video_search):
                a = save_video_with_ytdlp("ytsearch%d:%s" % (i + 1, q), videos_dir, "search-%02d" % (i + 1), query=True)
                if a:
                    page = {"url": "ytsearch:%s" % q, "depth": 0, "status": "ok", "images": 0, "videos": 0}
                    add_video(meta, page, a, rel, args, images_dir, "ytsearch:%s" % q, 0)
                    meta["pages"].append(page)
    meta["images"] = prune_assets(dedupe_assets(meta["images"], brief), brief, args.max_assets)
    meta["videos"] = prune_assets(dedupe_assets(meta["videos"], brief), brief, args.max_videos)

    # 每条的截图兜底：至少补到 screenshot_min 张；原文截图空白/失败时退到 aihot 条目页
    need_shots = max(1, getattr(args, "screenshot_min", 1)) if getattr(args, "screenshots", True) else 0
    if len(meta["screenshots"]) < need_shots:
        cands = [u for u in (meta["original_url"], meta["aihot_url"]) if u]
        for url in cands:
            if len(meta["screenshots"]) >= need_shots:
                break
            take_shot(url)
    meta["coverage"] = coverage_of(meta, brief)
    write_json(item_dir / "meta.json", meta)
    return meta


def run_collect(args):
    wd = Path(args.workdir).expanduser().resolve()
    if not wd.is_dir():
        _cli.fail(_cli.USAGE, "项目目录不存在：%s" % wd)
    source = args.source or ""
    provider_name = args.provider or "auto"
    if args.seeds:
        data = read_json(Path(args.seeds).expanduser(), {}) or {}
        seeds = data.get("seeds") if isinstance(data, dict) else data
        if not isinstance(seeds, list) or not seeds:
            _cli.fail(_cli.USAGE, "seeds 文件格式不对：需要 {\"seeds\": [...]} 或数组")
        provider_name = "seeds"
        batch = args.batch or Path(args.seeds).stem
    else:
        if not source:
            _cli.fail(_cli.USAGE, "需要 source（来源链接 / 关键词 / 原文 URL）或 --seeds")
        if provider_name == "auto":
            if source.startswith("http") and "aihot.news" in source:
                provider_name = "aihot"
            elif source.startswith("http"):
                provider_name = "aihot"
            elif Path(source).suffix == ".json" and Path(source).is_file():
                data = read_json(Path(source), {}) or {}
                seeds = data.get("seeds") if isinstance(data, dict) else data
                provider_name = "seeds"
                batch = args.batch or Path(source).stem
            else:
                if "agent_reach" in providers.available() and (SKILL_ROOT / "scripts" / "agent_reach.py").is_file():
                    provider_name = "agent_reach"
                else:
                    _cli.fail(_cli.USAGE, "关键词检索需要指定发现层：--provider <名>（可用：%s）或 --seeds <种子文件>；也可直接传原文 URL"
                              % "、".join(providers.available()))
        if provider_name != "seeds":
            mod = providers.load(provider_name)
            try:
                seeds = mod.seeds(source, limit=args.max_items)
            except Exception as e:
                _cli.fail(_cli.REMOTE_FAILED, "发现层失败：%s" % e)
            m = re.search(r"/daily/(\d{4}-\d{2}-\d{2})", source)
            first_id = str((seeds[0].get("id") if seeds else "") or "")
            if args.batch:
                batch = args.batch
            elif m:
                batch = m.group(1)
            elif first_id.startswith("story-"):
                batch = first_id
            else:
                batch = slug(source, "research")
    if not seeds:
        _cli.fail(_cli.ERROR, "发现层没有返回任何线索")
    if args.max_items:
        seeds = seeds[:args.max_items]
    out_root = wd / args.out / batch
    out_root.mkdir(parents=True, exist_ok=True)
    brief = load_brief(wd, args.style, args.min_side)
    manifest_path = out_root / "manifest.json"
    manifest = read_json(manifest_path, {}) or {}
    manifest.update({"schema": 1, "batch": batch, "source": source or args.seeds, "provider": provider_name,
                     "brief": brief, "updated_at": now_iso(), "items": manifest.get("items") or []})
    print("素材批次：%s（provider=%s，%d 条线索）" % (out_root, provider_name, len(seeds)))
    print("采集 brief：风格=%s · 画幅=%s · 最小短边=%d · 动态目标=%s · 素材类型=%s" % (
        brief["style"] or "无", brief["aspect"], brief["min_short_side"],
        brief["moving_target"] or "无", "、".join(brief["material_types"]) or "不限"))
    for i, seed in enumerate(seeds):
        seed["_idx"] = i
        print("  [%d/%d] %s" % (i + 1, len(seeds), (seed.get("title") or seed.get("original_url") or "")[:60]))
        meta = collect_item(seed, out_root, args, brief)
        manifest["items"] = [x for x in manifest["items"] if x.get("id") != meta["id"]] + [meta]
        write_json(manifest_path, manifest)
        cov = meta["coverage"]
        print("      页面 %d · 图 %d · 视频 %d · 截图 %d · 文本 %d · 动态占比 %.0f%%" % (
            len(meta["pages"]), cov["images"], cov["videos"], cov["screenshots"], cov.get("texts", 0), cov["moving_ratio"] * 100))
        for g in cov["gaps"]:
            print("      [缺口] %s" % g)
    # 缺口回填：完全没素材的条目用 Agent-Reach 按标题补搜（最多 3 条）
    items = list(manifest["items"])
    def _empty(it):
        return not (it.get("images") or it.get("videos") or it.get("screenshots") or it.get("texts"))
    if getattr(args, "backfill", True) and "agent_reach" in providers.available():
        missing = [it for it in items if _empty(it)]
        if missing:
            mod = providers.load("agent_reach")
            for it in missing[:3]:
                q = (it.get("title") or "")[:40]
                if not q:
                    continue
                try:
                    bseeds = mod.seeds(q, 2)
                except Exception as exc:
                    print("      [回填失败] %s" % str(exc)[:120])
                    continue
                for j, bseed in enumerate(bseeds[:2]):
                    bseed["id"] = "backfill-" + (it.get("id") or "item")[:18] + "-%d" % j
                    bseed["backfill_for"] = it.get("id")
                    meta = collect_item(bseed, out_root, args, brief)
                    manifest["items"] = [x for x in manifest["items"] if x.get("id") != meta["id"]] + [meta]
                    items.append(meta)
                    print("      [回填] %s → 图%d 视频%d 截图%d" % (
                        (bseed.get("title") or "")[:30], len(meta.get("images") or []),
                        len(meta.get("videos") or []), len(meta.get("screenshots") or [])))
            write_json(manifest_path, manifest)
    # 图库降级：真实回填后仍无图/视频/截图的条目，用图库 b-roll 兜底（单独 stock/，不计入证据覆盖）
    if getattr(args, "stock_fallback", True):
        items = list(manifest["items"])

        def _no_visual(it):
            return not (it.get("images") or it.get("videos") or it.get("screenshots"))

        missing = [it for it in items if _no_visual(it)]
        if missing:
            import stock
            avail = stock.configured()
            if avail:
                for it in missing[:5]:
                    q = (getattr(args, "stock_query", "") or "").strip() or stock.query_from_text(
                        (it.get("title") or "") + " " + (it.get("summary") or ""))
                    if not q:
                        print("      [图库降级] %s 无英文查询词，跳过（可用 --stock-query 指定）" % (it.get("id") or ""))
                        continue
                    cands, errs = stock.search(q, orientation=brief.get("orientation") or "landscape",
                                               limit=getattr(args, "stock_limit", 4))
                    if not cands:
                        if errs:
                            print("      [图库降级] %s 失败：%s" % (it.get("id") or "", "；".join(errs)[:160]))
                        continue
                    item_dir = out_root / (it.get("id") or "item")
                    base = out_root.parents[2]

                    def _rel(p):
                        try:
                            return str(Path(p).relative_to(base))
                        except Exception:
                            return str(p)

                    saved = []
                    for c in cands:
                        kind = c.get("kind") or "image"
                        if kind == "video":
                            a = save_asset(c["url"], item_dir / "stock" / "videos", "video",
                                           max_bytes=40 * 1024 * 1024, deadline=40)
                        else:
                            a = save_asset(c["url"], item_dir / "stock" / "images", "image",
                                           max_bytes=12 * 1024 * 1024, min_side=0)
                        if not a:
                            continue
                        a.update({"source_type": "stock", "provider": c.get("provider") or "",
                                  "license": c.get("license") or "", "query": q,
                                  "title": c.get("title") or "", "author": c.get("author") or "",
                                  "page_url": c.get("page_url") or "", "url": c.get("url") or ""})
                        if kind == "video":
                            a.update(_video_info(a["path"]))
                        a["path"] = _rel(a["path"])
                        saved.append(a)
                        if len(saved) >= getattr(args, "stock_limit", 4):
                            break
                    if not saved:
                        continue
                    it["stock"] = {"query": q, "items": saved}
                    cov = it.setdefault("coverage", {})
                    cov["stock_only"] = True
                    gaps = cov.setdefault("gaps", [])
                    msg = "仅图库 b-roll 兜底（%s，%d 项），缺真实原文素材：需人工补源或换来源" % (
                        "、".join(sorted({s["provider"] for s in saved if s.get("provider")})), len(saved))
                    if msg not in gaps:
                        gaps.append(msg)
                    write_json(item_dir / "meta.json", it)
                    print("      [图库降级] %s → %d 项 b-roll（query=%s）" % (it.get("id") or "", len(saved), q[:40]))
            elif missing:
                print("      [图库降级] 未配置 PEXELS/PIXABAY/COVERR 密钥，跳过 %d 条空条目" % len(missing))
    # 覆盖门禁：空条目直接失败；严格模式要求有图/视频的条目过半
    items = manifest["items"]
    empty = [it.get("id") for it in items if _empty(it) and not (it.get("stock") or {}).get("items")]
    stock_only = [it.get("id") for it in items
                  if not (it.get("images") or it.get("videos") or it.get("screenshots"))
                  and (it.get("stock") or {}).get("items")]
    no_visual = [it.get("id") for it in items if not (it.get("images") or it.get("videos"))]
    coverage_report = {
        "items": len(items), "empty_items": empty, "stock_only_items": stock_only,
        "items_without_image_or_video": no_visual,
        "with_visual_ratio": round(1 - len(no_visual) / max(1, len(items)), 3),
        "strict": bool(getattr(args, "strict_coverage", False)),
    }
    manifest["coverage_report"] = coverage_report
    write_json(manifest_path, manifest)
    print("完成：%s（空条目 %d，图库兜底 %d，无图/视频条目 %d/%d）" % (
        manifest_path, len(empty), len(stock_only), len(no_visual), len(items)))
    _cli.report(batch=batch, provider=provider_name, items=len(items), manifest=str(manifest_path),
                brief=brief, coverage=coverage_report)
    if empty:
        _cli.fail(_cli.ERROR, "素材覆盖门禁未通过：%d 条完全没有素材（%s）；换来源或补截图后重跑" % (
            len(empty), "、".join(empty[:5])))
    if getattr(args, "strict_coverage", False) and coverage_report["with_visual_ratio"] < 0.5:
        _cli.fail(_cli.ERROR, "素材覆盖门禁未通过：只有 %.0f%% 条目有图片/视频（要求 ≥50%%）；补来源或关闭 --strict-coverage" % (
            coverage_report["with_visual_ratio"] * 100))


def cmd_providers(_args):
    print("内置 provider：%s" % ", ".join(providers.available()))
    print("外部 provider：把 seeds JSON 用 --seeds 传入，或在 scripts/material/providers/ 下按契约新增模块")
    _cli.report(providers=providers.available())


def cmd_list(args):
    wd = Path(args.workdir).expanduser().resolve()
    root = wd / args.out
    found = sorted(root.glob("*/manifest.json"))
    if not found:
        print("还没有素材批次：%s" % root)
        return
    for mp in found:
        m = read_json(mp, {}) or {}
        br = m.get("brief") or {}
        print("\n[批次] %s · %s · %s 条 · 风格=%s" % (m.get("batch"), m.get("provider"), len(m.get("items") or []), br.get("style") or "无"))
        for it in m.get("items") or []:
            cov = it.get("coverage") or {}
            gaps = "；".join(cov.get("gaps") or [])
            print("  - %s | 图%d 视频%d 截图%d | 动态%.0f%% | %s%s" % (
                it.get("id"), len(it.get("images") or []), len(it.get("videos") or []), len(it.get("screenshots") or []),
                (cov.get("moving_ratio") or 0) * 100, (it.get("title") or "")[:44], (" | 缺口: " + gaps) if gaps else ""))
    _cli.report(batches=len(found))


def build_parser():
    p = argparse.ArgumentParser(description="kivi-material 素材采集")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("collect")
    sp.add_argument("source", nargs="?")
    sp.add_argument("--workdir", required=True)
    sp.add_argument("--provider", default="auto")
    sp.add_argument("--seeds")
    sp.add_argument("--batch")
    sp.add_argument("--out", default="assets/research")
    sp.add_argument("--max-items", type=int, default=0)
    sp.add_argument("--max-pages", type=int, default=MAX_PAGES_DEFAULT)
    sp.add_argument("--max-assets", type=int, default=12)
    sp.add_argument("--max-videos", type=int, default=4)
    sp.add_argument("--style", default="", help="风格模板 id 或 style-template.json；不传时自动读 workdir/design/style-template.json")
    sp.add_argument("--min-side", type=int, default=-1, help="图片短边下限，默认按 brief 取 400，0 为不限")
    sp.add_argument("--depth", type=int, default=1)
    sp.add_argument("--screenshots", action="store_true", default=True)
    sp.add_argument("--no-screenshots", dest="screenshots", action="store_false")
    sp.add_argument("--screenshot-min", type=int, default=1)
    sp.add_argument("--video-frames", type=int, default=3)
    sp.add_argument("--video-search", type=int, default=2, help="页面无视频时用 yt-dlp 搜索补视频条数；0 关闭")
    sp.add_argument("--search-query", default="", help="补搜视频时使用的关键词，默认取条目标题 + demo video")
    sp.add_argument("--strict-coverage", action="store_true", help="要求至少一半条目有图片/视频，否则失败")
    sp.add_argument("--no-backfill", dest="backfill", action="store_false", default=True)
    sp.add_argument("--stock-fallback", action="store_true", default=True, help="真实回填后仍零素材的条目用图库 b-roll 兜底")
    sp.add_argument("--no-stock-fallback", dest="stock_fallback", action="store_false")
    sp.add_argument("--stock-query", default="", help="图库降级查询词（英文）；默认从标题/摘要抽英文词")
    sp.add_argument("--stock-limit", type=int, default=4, help="每条空条目图库 b-roll 数量上限")
    sp.set_defaults(func=run_collect)
    sp = sub.add_parser("providers")
    sp.set_defaults(func=cmd_providers)
    sp = sub.add_parser("list")
    sp.add_argument("--workdir", required=True)
    sp.add_argument("--out", default="assets/research")
    sp.set_defaults(func=cmd_list)
    return p


def main():
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    _cli.run(main)
