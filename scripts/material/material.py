"""素材层：把发现层给的线索级联抓成素材包。

  python scripts/material/material.py collect <日报链接|事件链接|关键词|原文URL> --workdir <wd>
  python scripts/material/material.py collect --provider seeds --seeds seeds.json --workdir <wd>
  python scripts/material/material.py providers
  python scripts/material/material.py list --workdir <wd>

发现层 provider 在 scripts/material/providers/，内置 aihot，可按同一契约增加 last30days、agent-reach 等。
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
VID_EXT = (".mp4", ".webm", ".mov")
SKIP_WORDS = ("logo", "icon", "favicon", "sprite", "avatar", "emoji", "placeholder", "spinner", "blank.")
SKIP_HOSTS = ("x.com", "twitter.com", "t.me", "facebook.com", "instagram.com", "linkedin.com")
CASCADE_HINTS = ("github.com", "youtube.com/watch", "youtu.be/", "bilibili.com/video", "arxiv.org/",
                 "docs.", "developer.", "platform.", "huggingface.co", "blog.google", "openai.com/index")
MAX_PAGES_DEFAULT = 3
MAX_IMAGES_PAGE = 10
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


def extract_page(html, base):
    images, videos, links = [], [], []
    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']'):
        images += re.findall(pat, html, re.I)
    for pat in (r'<meta[^>]+(?:property|name)=["\']og:video(?::url)?["\'][^>]+content=["\']([^"\']+)',
                r'<video[^>]+src=["\']([^"\']+)', r'<source[^>]+src=["\']([^"\']+)'):
        videos += re.findall(pat, html, re.I)
    videos += re.findall(r'https?://[^"\'\s<>\\]+?\.(?:mp4|webm)(?:\?[^"\'\s<>\\]*)?', html, re.I)
    for pat in (r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)', r'<img[^>]+srcset=["\']([^"\']+)'):
        images += re.findall(pat, html, re.I)
    for pat in (r'<source[^>]+srcset=["\']([^"\']+)',):
        images += re.findall(pat, html, re.I)
    for href in re.findall(r'<a[^>]+href=["\']([^"\']+)', html, re.I):
        links.append(clean_url(href, base))

    def norm(items, exts, limit):
        out, seen = [], set()
        for it in items:
            u = clean_url(it.split(",")[0].strip().split(" ")[0], base)
            if not u or u in seen:
                continue
            low = u.lower()
            if not looks_media(low, exts) and "image" not in low and "cdn" not in low:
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
            "links": list(dict.fromkeys(l for l in links if l.startswith("http")))}


def filename_for(url, kind):
    path = urllib.parse.urlparse(url).path
    name = os.path.basename(path) or (kind + ".bin")
    name = re.sub(r"[^\w.\-]+", "_", name)[:80]
    if "." not in name:
        name += ".jpg" if kind == "image" else ".mp4"
    return name


def save_asset(url, dest_dir, kind, referer="", max_bytes=15 * 1024 * 1024, deadline=25):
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
    HASHES.add(h)
    dest_dir.mkdir(parents=True, exist_ok=True)
    p = dest_dir / ("%s-%s" % (h[:8], filename_for(url, kind)))
    p.write_bytes(raw)
    return {"path": str(p), "url": url, "sha256": h[:16], "bytes": len(raw)}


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


def screenshot(url, out_path):
    exe = find_browser()
    if not exe:
        return False
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                        "--window-size=1440,900", "--virtual-time-budget=6000",
                        "--screenshot=%s" % out_path, url],
                       capture_output=True, timeout=45)
        return out_path.is_file() and out_path.stat().st_size > 2048
    except Exception:
        return False


def slug(text, fallback):
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", (text or "").strip()).strip("-").lower()
    return s[:40] or fallback


def collect_item(seed, out_root, args):
    idx = seed.get("_idx", 0)
    item_id = slug(seed.get("id") or "", "item-%02d" % idx)
    if item_id.startswith("item-") and not seed.get("id"):
        item_id = "%s-%s" % (item_id, hashlib.sha1((seed.get("original_url") or "").encode()).hexdigest()[:6])
    item_dir = out_root / item_id
    item_dir.mkdir(parents=True, exist_ok=True)
    images_dir, videos_dir, shots_dir = item_dir / "images", item_dir / "videos", item_dir / "screenshots"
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
        "collected_at": now_iso(),
        "reports": seed.get("reports") or [],
        "pages": [],
        "images": [],
        "videos": [],
        "screenshots": [],
    }
    queue = []
    if meta["original_url"]:
        queue.append((meta["original_url"], 0))
    for u in seed.get("extra_links") or []:
        queue.append((u, 1))
    seen_pages = set()
    pages_done = 0
    max_pages = args.max_pages
    for url, depth in queue:
        if pages_done >= max_pages:
            break
        if not url or url in seen_pages:
            continue
        host = urllib.parse.urlparse(url).netloc.lower()
        if any(h in host for h in SKIP_HOSTS):
            if args.screenshots and depth == 0:
                shot = shots_dir / "page-01.png"
                if screenshot(url, shot):
                    meta["screenshots"].append({"path": rel(shot), "url": url})
            continue
        seen_pages.add(url)
        pages_done += 1
        page = {"url": url, "depth": depth, "status": "ok", "images": 0, "videos": 0}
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
        ex = extract_page(html, final_url)
        for u in ex["images"]:
            if len(meta["images"]) >= args.max_assets:
                break
            a = save_asset(u, images_dir, "image", referer=final_url, max_bytes=12 * 1024 * 1024)
            if a:
                a["path"] = rel(a["path"])
                a["from_page"] = final_url
                a["depth"] = depth
                meta["images"].append(a)
                page["images"] += 1
        for u in ex["videos"]:
            if len(meta["videos"]) >= args.max_videos:
                break
            a = save_asset(u, videos_dir, "video", referer=final_url, max_bytes=40 * 1024 * 1024, deadline=35)
            if a:
                a["path"] = rel(a["path"])
                a["from_page"] = final_url
                a["depth"] = depth
                meta["videos"].append(a)
                page["videos"] += 1
        if depth < args.depth:
            follow = [u for u in ex["links"] if any(h in u.lower() for h in CASCADE_HINTS)]
            for u in follow[:2]:
                if u not in seen_pages:
                    queue.append((u, depth + 1))
        meta["pages"].append(page)
    if args.screenshots and meta["original_url"] and not meta["screenshots"]:
        shot = shots_dir / "page-01.png"
        if screenshot(meta["original_url"], shot):
            meta["screenshots"].append({"path": rel(shot), "url": meta["original_url"]})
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
            _cli.fail(_cli.USAGE, "需要 source（日报链接 / 事件链接 / 关键词 / 原文 URL）或 --seeds")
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
                provider_name = "aihot"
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
    manifest_path = out_root / "manifest.json"
    manifest = read_json(manifest_path, {}) or {}
    manifest.update({"schema": 1, "batch": batch, "source": source or args.seeds, "provider": provider_name,
                     "updated_at": now_iso(), "items": manifest.get("items") or []})
    print("素材批次：%s（provider=%s，%d 条线索）" % (out_root, provider_name, len(seeds)))
    for i, seed in enumerate(seeds):
        seed["_idx"] = i
        print("  [%d/%d] %s" % (i + 1, len(seeds), (seed.get("title") or seed.get("original_url") or "")[:60]))
        meta = collect_item(seed, out_root, args)
        manifest["items"] = [x for x in manifest["items"] if x.get("id") != meta["id"]] + [meta]
        write_json(manifest_path, manifest)
        print("      页面 %d · 图 %d · 视频 %d · 截图 %d" % (len(meta["pages"]), len(meta["images"]), len(meta["videos"]), len(meta["screenshots"])))
    print("完成：%s" % manifest_path)
    _cli.report(batch=batch, provider=provider_name, items=len(seeds), manifest=str(manifest_path))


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
        print("\n[批次] %s · %s · %s 条" % (m.get("batch"), m.get("provider"), len(m.get("items") or [])))
        for it in m.get("items") or []:
            print("  - %s | 图%d 视频%d 截图%d | %s" % (it.get("id"), len(it.get("images") or []), len(it.get("videos") or []), len(it.get("screenshots") or []), (it.get("title") or "")[:44]))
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
    sp.add_argument("--max-assets", type=int, default=8)
    sp.add_argument("--max-videos", type=int, default=2)
    sp.add_argument("--depth", type=int, default=1)
    sp.add_argument("--screenshots", action="store_true", default=True)
    sp.add_argument("--no-screenshots", dest="screenshots", action="store_false")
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
