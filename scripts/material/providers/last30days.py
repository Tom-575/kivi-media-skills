"""last30days 发现层 provider：用近 30 天社交/社区检索产出线索种子。

上游：https://github.com/mvanhorn/last30days-skill（vendored 在 vendor/last30days）。
调用其 Python 引擎的机器可读 JSON：`--emit=json --json-profile=agent`。
只负责发现与映射，不下载素材；图片/视频由采集层顺 original_url 抓取。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_HOME = ROOT / "vendor" / "last30days"
ENGINE_REL = Path("skills") / "last30days" / "scripts" / "last30days.py"
DEFAULT_DAYS = 30
DEFAULT_MAX_RESULTS = 12
TIMEOUT_S = 420


def _engine() -> Path:
    home = Path(os.environ.get("LAST30DAYS_HOME", "") or DEFAULT_HOME).expanduser()
    engine = home / ENGINE_REL
    if not engine.is_file():
        raise RuntimeError("缺少 last30days 引擎：%s（先 vendor 到 vendor/last30days 或设置 LAST30DAYS_HOME）" % engine)
    return engine


def _run(topic: str, limit: int) -> dict:
    engine = _engine()
    days = os.environ.get("LAST30DAYS_DAYS", str(DEFAULT_DAYS))
    extra = [x for x in os.environ.get("LAST30DAYS_ARGS", "").split() if x]
    cmd = [sys.executable, str(engine), topic,
           "--emit=json", "--json-profile=agent",
           "--max-results", str(limit or DEFAULT_MAX_RESULTS),
           "--days", days, "--no-browser-cookies", *extra]
    env = os.environ.copy()
    env["LAST30DAYS_NO_STAR_PROMPT"] = "1"
    # 不往用户全局 Documents 写原始研究数据
    env.setdefault("LAST30DAYS_MEMORY_DIR", str(ROOT / "vendor" / "last30days" / ".memory"))
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=TIMEOUT_S, env=env, cwd=str(engine.parents[3]))
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError((proc.stderr or "last30days 无输出").strip()[-300:])
    try:
        return json.loads(raw)
    except Exception:
        idx = raw.find("{")
        if idx < 0:
            raise RuntimeError("last30days 输出不是 JSON：%s" % raw[:200])
        return json.loads(raw[idx:])


def _seed(item: dict, idx: int) -> dict | None:
    if not isinstance(item, dict):
        return None
    url = (item.get("url") or item.get("candidate_id") or "").strip()
    if not url.startswith("http"):
        return None
    src = str(item.get("source") or "web")
    title = str(item.get("title") or "").strip()
    summary = str(item.get("summary") or "").strip()
    eng = item.get("engagement") if isinstance(item.get("engagement"), dict) else {}
    if eng and not summary:
        summary = "engagement: " + ", ".join("%s=%s" % (k, v) for k, v in eng.items())
    return {
        "id": "l30d-%s-%s" % (src, hashlib.sha1(url.encode()).hexdigest()[:8]),
        "title": title[:200],
        "summary": summary[:500],
        "source_name": "last30days · %s" % src,
        "original_url": url,
        "aihot_url": "",
        "published_at": str(item.get("published_at") or ""),
        "provider": "last30days",
        "story_public_id": "",
        "extra_links": [],
        "media_urls": [],
        "channel": src,
        "platform": src,
        "author": "",
        "engagement": eng,
        "relevance_score": item.get("relevance_score"),
    }


def seeds(source, limit=0):
    topic = (source or "").strip()
    if not topic:
        raise ValueError("last30days provider 需要主题或关键词，例如：--provider last30days 'AI video generation'")
    data = _run(topic, limit)
    out, seen = [], set()
    for i, item in enumerate(data.get("results") or []):
        seed = _seed(item, i)
        if not seed or seed["original_url"] in seen:
            continue
        seen.add(seed["original_url"])
        out.append(seed)
        if limit and len(out) >= limit:
            break
    if not out:
        raise RuntimeError("last30days 没有搜到结果：%s" % (data.get("source_status") or ""))
    return out
