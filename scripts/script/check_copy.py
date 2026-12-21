"""文案体检：字数、预计时长、句长、占位符、script.json 的关键词/章节是否在文案里。

  python scripts/script/check_copy.py --workdir <wd>
  python scripts/script/check_copy.py --copy copy.txt --rate 4.8
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import normalize_text, read_json, read_text, sha256_file  # noqa: E402

PLACEHOLDER_RE = re.compile(r"(TODO|TBD|FIXME|待补|待定|XXX|\[[^\]]*\])")


def analyze(text, rate=4.8, max_sentence=40):
    compact = re.sub(r"\s+", "", text)
    chars = len(compact)
    raw = re.split(r"[。！？!?…]+", text)
    sentences = [re.sub(r"\s+", "", s) for s in raw if s.strip()]
    long_sentences = [s for s in sentences if len(s) > max_sentence]
    placeholders = PLACEHOLDER_RE.findall(text)
    return {
        "chars": chars,
        "est_seconds": round(chars / rate, 1) if rate > 0 else None,
        "sentences": len(sentences),
        "avg_chars_per_sentence": round(chars / len(sentences), 1) if sentences else 0,
        "long_sentences": long_sentences[:10],
        "long_count": len(long_sentences),
        "placeholders": sorted(set(placeholders)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir")
    ap.add_argument("--copy")
    ap.add_argument("--script")
    ap.add_argument("--rate", type=float, default=4.8)
    ap.add_argument("--max-sentence", type=int, default=40)
    ap.add_argument("--target-seconds", type=float, default=0)
    a = ap.parse_args()

    wd = Path(a.workdir).expanduser().resolve() if a.workdir else None
    copy_path = None
    if wd is not None:
        copy_path = wd / "copy.txt"
        if a.copy:
            src = Path(a.copy).expanduser()
            if not src.is_file():
                _cli.fail(_cli.USAGE, "找不到文案文件：%s" % src)
            if src.resolve() != copy_path.resolve():
                copy_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, copy_path)
    elif a.copy:
        copy_path = Path(a.copy).expanduser()
    if copy_path is None:
        _cli.fail(_cli.USAGE, "需要 --workdir 或 --copy")
    if not copy_path.is_file():
        _cli.fail(_cli.ERROR, "找不到文案：%s" % copy_path)

    text = read_text(copy_path)
    if not text.strip():
        _cli.fail(_cli.ERROR, "文案为空：%s" % copy_path)

    res = analyze(text, rate=a.rate, max_sentence=a.max_sentence)
    issues, warnings = [], []
    if res["placeholders"]:
        issues.append("文案含占位符：%s" % "、".join(res["placeholders"]))
    if res["long_count"]:
        warnings.append("有 %d 句超过 %d 字，建议拆短" % (res["long_count"], a.max_sentence))
    if a.target_seconds and res["est_seconds"]:
        lo, hi = a.target_seconds * 0.85, a.target_seconds * 1.08
        if res["est_seconds"] > hi:
            issues.append("预计 %.1f 秒超过目标 %.1f 秒上限（建议压到约 %d 字以内）" % (
                res["est_seconds"], a.target_seconds, int(hi * a.rate)))
        elif res["est_seconds"] < lo:
            warnings.append("预计 %.1f 秒低于目标 %.1f 秒下限，可补信息" % (res["est_seconds"], a.target_seconds))

    script_path = Path(a.script).expanduser() if a.script else (wd / "script.json" if wd else None)
    script_info = {"present": False}
    if script_path and script_path.is_file():
        script_info["present"] = True
        script = read_json(script_path, {}) or {}
        norm = normalize_text(text)
        missing_chapters = []
        for ch in script.get("chapters") or []:
            key = ch.get("startKey") or ""
            if key and normalize_text(key) not in norm:
                missing_chapters.append(ch.get("id") or key)
        if missing_chapters:
            issues.append("script.json 章节 startKey 不在文案中：%s" % "、".join(missing_chapters))
        missing_kw = [k for k in (script.get("keywords") or []) if normalize_text(k) not in norm]
        if missing_kw:
            warnings.append("关键词不在文案中：%s" % "、".join(missing_kw))
        script_info.update({
            "chapters": len(script.get("chapters") or []),
            "sentences": len(script.get("sentences") or []),
            "keywords": len(script.get("keywords") or []),
        })
    else:
        warnings.append("script.json 尚未生成（审稿通过时 pipeline 会生成最小结构）")

    _cli.report(
        copy=str(copy_path),
        copy_sha256=sha256_file(copy_path, 16),
        chars=res["chars"],
        est_seconds=res["est_seconds"],
        sentences=res["sentences"],
        avg_chars_per_sentence=res["avg_chars_per_sentence"],
        long_sentences=res["long_sentences"],
        placeholders=res["placeholders"],
        script=script_info,
        issues=issues,
        warnings=warnings,
        next="按 issues/warnings 修改文案，然后交给用户审稿；通过后运行 python scripts/pipeline.py script --workdir <wd> --approve \"用户原话\"",
    )
    print("文案 %d 字，约 %.1f 秒，%d 句；问题 %d，提醒 %d" % (
        res["chars"], res["est_seconds"] or 0, res["sentences"], len(issues), len(warnings)))
    for x in issues:
        print("  [问题] " + x)
    for x in warnings:
        print("  [提醒] " + x)
    if issues:
        _cli.fail(_cli.ERROR, "文案体检未通过：%s" % "；".join(issues))


if __name__ == "__main__":
    _cli.run(main)
