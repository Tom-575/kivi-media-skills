"""AIHOT 发现层 provider：把日报 / 事件 / 条目 / 热点 / 关键词变成种子。

只负责发现与链路，不下载素材。接口说明见 https://aihot.news/api/v1/agent 与 https://aihot.news/openapi-v1.json。
"""
import json
import re
import urllib.parse
import urllib.request

BASE = "https://aihot.news"
UA = "kivi-material/1.0 (+https://aihot.news/agent)"
OFFICIAL_HINTS = ("blog.google", "openai.com", "anthropic.com", "meta.ai", "deepmind.google",
                  "ai.meta.com", "github.com", "arxiv.org", "microsoft.com", "huggingface.co")


def _get_json(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        import gzip
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8", "replace"))


def _seed(item, provider="aihot", extra=None):
    links = item.get("links") or {}
    seed = {
        "id": item.get("id") or "",
        "title": item.get("title") or "",
        "summary": item.get("summary") or "",
        "source_name": (item.get("source") or {}).get("name") or "",
        "original_url": links.get("original") or "",
        "aihot_url": links.get("aihot") or "",
        "published_at": item.get("publishedAt") or item.get("published_at") or "",
        "provider": provider,
        "story_public_id": item.get("storyPublicId") or "",
        "extra_links": [],
    }
    if extra:
        seed.update(extra)
    return seed


def seeds(source, limit=0):
    s = (source or "").strip()
    m = re.search(r"/daily/(\d{4}-\d{2}-\d{2})", s)
    if m:
        return daily(m.group(1), limit)
    m = re.search(r"/story/([0-9a-f-]{8,})", s)
    if m:
        return story(m.group(1))
    m = re.search(r"/items/([a-z0-9]+)", s)
    if m:
        return item(m.group(1))
    if re.search(r"/hot(?:$|\?)", s):
        return hot(limit)
    if s.startswith("http"):
        return direct(s)
    return search(s, limit)


def daily(date, limit=0):
    d = _get_json("/api/v1/dailies/%s" % date)
    out = []
    for sec in ((d.get("report") or {}).get("sections") or []):
        for it in sec.get("items") or []:
            out.append(_seed(it, extra={"section": sec.get("label", ""), "batch": date}))
    return out[:limit] if limit else out


def hot(limit=0):
    d = _get_json("/api/v1/hot-topics")
    out = [_seed(it, provider="aihot-hot") for it in (d.get("items") or [])]
    return out[:limit] if limit else out


def item(item_id):
    d = _get_json("/api/v1/hot-topics")
    for it in d.get("items") or []:
        if it.get("id") == item_id:
            return [_seed(it)]
    raise ValueError("条目 %s 不在当前热点列表里；请改用日报链接、事件链接或直接给原文 URL" % item_id)


def search(q, limit=0):
    n = limit or 8
    d = _get_json("/api/v1/items?q=%s&limit=%d" % (urllib.parse.quote(q), n))
    out = [_seed(it, provider="aihot-search") for it in (d.get("items") or [])]
    return out[:limit] if limit else out


def direct(url):
    return [{
        "id": "", "title": "", "summary": "", "source_name": "direct", "original_url": url,
        "aihot_url": "", "published_at": "", "provider": "direct", "story_public_id": "", "extra_links": [],
    }]


def story(public_id):
    d = _get_json("/api/v1/stories/%s" % public_id)
    st = d.get("story") or {}
    reports = st.get("reports") or []
    links = [r.get("links", {}).get("original") for r in reports if (r.get("links") or {}).get("original")]
    links = list(dict.fromkeys(links))
    official = [u for u in links if any(h in u for h in OFFICIAL_HINTS)]
    primary = official[0] if official else (links[0] if links else "")
    others = [u for u in links if u != primary]
    seed = {
        "id": "story-" + public_id[:8],
        "title": st.get("title") or "",
        "summary": st.get("digest") or "",
        "source_name": "AIHOT Story · %d 条报道" % len(reports),
        "original_url": primary,
        "aihot_url": "https://aihot.news/story/%s" % public_id,
        "published_at": st.get("firstReportAt") or "",
        "provider": "aihot-story",
        "story_public_id": public_id,
        "extra_links": others[:8],
        "reports": [{"title": r.get("title"), "source": (r.get("source") or {}).get("name"),
                     "url": (r.get("links") or {}).get("original")} for r in reports],
    }
    return [seed]
