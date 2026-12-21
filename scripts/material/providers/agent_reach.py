"""Agent-Reach 发现层 provider：用项目内 agent_reach 搜索社交媒体与网页素材。

默认查询 douyin / weibo / xiaohongshu / bilibili / twitter / reddit / youtube / web，
把结果映射为统一种子；同时抽取结果里的图片/视频直链写入 `media_urls`，
供 material.py 直接下载，避免只依赖原文页面。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WRAPPER = ROOT / "scripts" / "agent_reach.py"
DEFAULT_CHANNELS = ("douyin", "weibo", "xiaohongshu", "bilibili", "twitter", "reddit", "youtube", "web")
MEDIA_HOSTS = ("twimg.com", "pbs.twimg.com", "mmbiz.qpic.cn", "xhscdn.com", "douyinpic.com",
               "byteimg.com", "bytecdn.cn", "bilibili.com", "hdslb.com", "ytimg.com",
               "redd.it", "redditmedia.com", "cdninstagram.com", "fbcdn.net")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
VID_EXT = (".mp4", ".webm", ".mov", ".m3u8")


def _is_media_url(url: str) -> bool:
    low = url.lower()
    if not low.startswith("http"):
        return False
    if any(low.split("?")[0].endswith(ext) for ext in IMG_EXT + VID_EXT):
        return True
    return any(h in low for h in MEDIA_HOSTS) and any(k in low for k in ("image", "video", "media", "cover", "thumb", "pic", "photo", "avatar"))


def _collect_media(obj, out: list[str], depth: int = 0) -> None:
    if depth > 5 or len(out) >= 12:
        return
    if isinstance(obj, str):
        if _is_media_url(obj) and obj not in out:
            out.append(obj)
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in ("url", "link", "src", "cover", "thumbnail", "image", "images",
                                  "media", "video", "video_url", "pic", "pics", "picture", "pictures",
                                  "attachments", "photos", "play_url", "download_url"):
                _collect_media(v, out, depth + 1)
            elif isinstance(v, (dict, list)):
                _collect_media(v, out, depth + 1)
        return
    if isinstance(obj, list):
        for v in obj[:20]:
            _collect_media(v, out, depth + 1)


def _run(args: list[str], timeout: int = 45) -> dict:
    env = os.environ.copy()
    proc = subprocess.run([sys.executable, str(WRAPPER), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=str(ROOT))
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError((proc.stderr or "agent_reach 无输出").strip()[:300])
    try:
        data = json.loads(raw)
    except Exception:
        # 兼容前面有日志行的情况：取最后一个 JSON 对象
        idx = raw.find("{")
        data = json.loads(raw[idx:]) if idx >= 0 else {}
    if not data.get("ok"):
        err = data.get("error") or {}
        raise RuntimeError(str(err.get("code") or err.get("message") or err)[:300])
    return data


def _seed_from_item(item: dict, channel: str, idx: int) -> dict | None:
    if not isinstance(item, dict):
        return None
    url = item.get("url") or item.get("link") or item.get("web_url") or item.get("permalink") or ""
    if not url:
        return None
    media: list[str] = []
    _collect_media(item, media)
    title = item.get("title") or item.get("text") or item.get("content") or item.get("name") or ""
    text = item.get("text") or item.get("description") or item.get("summary") or item.get("content") or ""
    author = item.get("author") or item.get("user") or item.get("username") or item.get("nickname") or ""
    if isinstance(author, dict):
        author = author.get("name") or author.get("screen_name") or author.get("nickname") or ""
    return {
        "id": "%s-%s" % (channel, item.get("id") or item.get("bvid") or idx),
        "title": str(title)[:200],
        "summary": str(text)[:500],
        "source_name": "%s%s" % (channel, (" · " + str(author)) if author else ""),
        "original_url": url,
        "aihot_url": "",
        "published_at": item.get("published_at") or item.get("created_at") or item.get("time") or "",
        "provider": "agent_reach",
        "extra_links": [],
        "media_urls": media[:8],
        "channel": channel,
        "author": str(author),
        "platform": channel,
    }


def seeds(source, limit=0):
    query = (source or "").strip()
    if not query:
        raise ValueError("agent_reach provider 需要关键词，例如：--provider agent_reach 'Gemini Helium'")
    if not WRAPPER.is_file():
        raise RuntimeError("缺少项目内 scripts/agent_reach.py；先迁移 vendor/agent-reach")
    channels = tuple(x.strip() for x in os.environ.get("AGENT_REACH_CHANNELS", "").split(",") if x.strip()) or DEFAULT_CHANNELS
    total_limit = limit or 12
    per = max(2, total_limit // max(1, len(channels)) + 1)
    out, seen, warnings = [], set(), []
    enrich_channels = {"bilibili", "youtube", "twitter", "reddit", "weibo", "xiaohongshu", "douyin"}
    for ch in channels:
        try:
            data = _run([ch, "search", query, "--limit", str(per), "--timeout", "25"], timeout=40)
        except Exception as exc:
            warnings.append("%s: %s" % (ch, str(exc)[:120]))
            continue
        enriched = 0
        for i, item in enumerate(data.get("items") or []):
            seed = _seed_from_item(item, ch, i)
            if not seed:
                continue
            key = seed["original_url"]
            if key in seen:
                continue
            # 搜索结果常常不带图；对社交/视频条目补一次 read 取封面、图片、视频直链
            if not seed["media_urls"] and ch in enrich_channels and enriched < 2:
                enriched += 1
                try:
                    detail = _run([ch, "read", key, "--timeout", "18"], timeout=28)
                    media = []
                    _collect_media(detail.get("items") or detail, media)
                    seed["media_urls"] = media[:8]
                except Exception:
                    pass
            seen.add(key)
            out.append(seed)
            if len(out) >= total_limit:
                break
        if len(out) >= total_limit:
            break
    if warnings:
        print("[agent_reach] 部分渠道失败：%s" % "；".join(warnings), file=sys.stderr)
    if not out:
        raise RuntimeError("agent_reach 没有搜到结果：%s" % ("；".join(warnings) or "无可用渠道"))
    return out[:total_limit]
