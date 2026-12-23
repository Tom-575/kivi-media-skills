"""图库降级素材源：Pexels / Pixabay / Coverr。

只作空条目兜底 b-roll：返回候选直链，由采集层下载并单独存 `stock/`，标记
`source_type=stock`，不计入证据覆盖判定。密钥读 keys.json（pexels/pixabay/coverr）
或环境变量 PEXELS_API_KEY / PIXABAY_API_KEY / COVERR_API_KEY；未配置的自动跳过。
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request

UA = "kivi-material/1.0"
TIMEOUT = 20
PROVIDERS = ("pexels", "pixabay", "coverr")
LICENSES = {
    "pexels": "Pexels License（免费可商用，无需署名；不得原样转售）",
    "pixabay": "Pixabay Content License（免费可商用，无需署名；不得原样转售）",
    "coverr": "Coverr License（免费可商用；不得原样转售）",
}


def _api_key(name: str) -> str:
    env = {"pexels": "PEXELS_API_KEY", "pixabay": "PIXABAY_API_KEY", "coverr": "COVERR_API_KEY"}[name]
    v = os.environ.get(env, "").strip()
    if v:
        return v
    try:
        import keys  # scripts/keys.py
        data = keys.load_keys().get(name) or {}
        return str(data.get("api_key") or "").strip()
    except Exception:
        return ""


def configured() -> dict[str, str]:
    return {p: k for p in PROVIDERS if (k := _api_key(p))}


def query_from_text(text: str, limit: int = 5) -> str:
    """从标题/摘要抽英文关键词（图库对中文支持弱）；无英文返回空串。"""
    words = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{2,}", text or "")
    stop = {"the", "and", "for", "with", "from", "that", "this", "are", "was", "you", "your",
            "has", "have", "how", "why", "what", "new", "its", "into", "not", "but", "all"}
    out, seen = [], set()
    for w in words:
        low = w.lower()
        if low in stop or low in seen:
            continue
        seen.add(low)
        out.append(w)
        if len(out) >= limit:
            break
    return " ".join(out)


def _get_json(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        import gzip
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8", "replace"))


def _orient_pexels(orientation: str) -> str:
    return "portrait" if orientation == "portrait" else "landscape"


def _pexels(query: str, kind: str, orientation: str, limit: int) -> list[dict]:
    key = _api_key("pexels")
    out = []
    hdr = {"Authorization": key}
    if kind in ("image", "both"):
        u = "https://api.pexels.com/v1/search?%s" % urllib.parse.urlencode(
            {"query": query, "orientation": _orient_pexels(orientation), "per_page": limit})
        for p in (_get_json(u, hdr).get("photos") or [])[:limit]:
            src = p.get("src") or {}
            url = src.get("large2x") or src.get("original") or src.get("large") or ""
            if not url:
                continue
            out.append({"provider": "pexels", "kind": "image", "url": url,
                        "width": p.get("width") or 0, "height": p.get("height") or 0,
                        "title": "", "author": p.get("photographer") or "", "page_url": p.get("url") or ""})
    if kind in ("video", "both"):
        u = "https://api.pexels.com/videos/search?%s" % urllib.parse.urlencode(
            {"query": query, "orientation": _orient_pexels(orientation), "per_page": limit})
        for v in (_get_json(u, hdr).get("videos") or [])[:limit]:
            files = [f for f in (v.get("video_files") or []) if f.get("link") and f.get("file_type") == "video/mp4"]
            files.sort(key=lambda f: (f.get("width") or 0) * (f.get("height") or 0))
            pick = next((f for f in files if 700 <= (f.get("width") or 0) <= 1920), files[-1] if files else None)
            if not pick:
                continue
            out.append({"provider": "pexels", "kind": "video", "url": pick["link"],
                        "width": pick.get("width") or v.get("width") or 0, "height": pick.get("height") or v.get("height") or 0,
                        "duration_s": v.get("duration") or 0, "title": "",
                        "author": (v.get("user") or {}).get("name") or "", "page_url": v.get("url") or ""})
    return out


def _pixabay(query: str, kind: str, orientation: str, limit: int) -> list[dict]:
    key = _api_key("pixabay")
    ori = "vertical" if orientation == "portrait" else "horizontal"
    out = []
    if kind in ("image", "both"):
        u = "https://pixabay.com/api/?%s" % urllib.parse.urlencode(
            {"key": key, "q": query, "image_type": "photo", "orientation": ori, "per_page": limit})
        for h in (_get_json(u).get("hits") or [])[:limit]:
            url = h.get("largeImageURL") or h.get("webformatURL") or ""
            if not url:
                continue
            out.append({"provider": "pixabay", "kind": "image", "url": url,
                        "width": h.get("imageWidth") or 0, "height": h.get("imageHeight") or 0,
                        "title": h.get("tags") or "", "author": h.get("user") or "", "page_url": h.get("pageURL") or ""})
    if kind in ("video", "both"):
        u = "https://pixabay.com/api/videos/?%s" % urllib.parse.urlencode(
            {"key": key, "q": query, "orientation": ori, "per_page": limit})
        for h in (_get_json(u).get("hits") or [])[:limit]:
            vs = h.get("videos") or {}
            v = vs.get("large") or vs.get("medium") or vs.get("small") or {}
            if not v.get("url"):
                continue
            out.append({"provider": "pixabay", "kind": "video", "url": v["url"],
                        "width": v.get("width") or 0, "height": v.get("height") or 0,
                        "duration_s": h.get("duration") or 0, "title": h.get("tags") or "",
                        "author": h.get("user") or "", "page_url": h.get("pageURL") or ""})
    return out


def _coverr(query: str, kind: str, orientation: str, limit: int) -> list[dict]:
    key = _api_key("coverr")
    if kind == "image":
        return []
    u = "https://api.coverr.co/videos?%s" % urllib.parse.urlencode(
        {"query": query, "urls": "true", "page_size": limit})
    data = _get_json(u, {"Authorization": "Bearer %s" % key})
    hits = data.get("hits") or data.get("videos") or data.get("items") or data.get("results") or []
    if isinstance(hits, dict):
        hits = hits.get("hits") or hits.get("items") or []
    out = []
    for v in hits[:limit]:
        urls = v.get("urls") or {}
        url = urls.get("mp4") or urls.get("mp4_download") or v.get("mp4") or ""
        if not url:
            continue
        out.append({"provider": "coverr", "kind": "video", "url": url,
                    "width": v.get("max_width") or v.get("width") or 0,
                    "height": v.get("max_height") or v.get("height") or 0,
                    "duration_s": v.get("duration") or 0, "title": v.get("title") or "",
                    "author": v.get("creator") or "", "page_url": v.get("url") or v.get("page_url") or ""})
    return out


_FUNCS = {"pexels": _pexels, "pixabay": _pixabay, "coverr": _coverr}


def search(query: str, kind: str = "both", orientation: str = "landscape", limit: int = 6,
           providers: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """按可用密钥依次搜索图库，返回 (候选列表, 错误列表)。单家失败不影响其他家。"""
    q = (query or "").strip()
    if not q:
        return [], ["图库查询词为空（标题无英文关键词时用 --stock-query 指定）"]
    keys = configured()
    names = [p for p in (providers or PROVIDERS) if p in keys]
    out, errors = [], []
    for name in names:
        try:
            items = _FUNCS[name](q, kind, orientation, limit)
            for it in items:
                it["license"] = LICENSES[name]
                it["query"] = q
            out.extend(items)
        except Exception as exc:
            errors.append("%s: %s" % (name, str(exc)[:120]))
    return out, errors
