"""voice 阶段后端：把锁定文案合成配音 + 逐词时间。

  python scripts/voice/run.py --workdir <wd> [--backend edge|qwen3tts|bailian] [--yes]

后端：edge（免费线上，默认，无需密钥）、qwen3tts（本地 Qwen3-TTS，路径见 config）、bailian（外部命令）。
产物：out/merged.wav、out/words.json、out/timeline.json、out/fingerprint.json
缺依赖时响亮报错，不假跑。
"""
import argparse
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import find_ffmpeg  # noqa: E402
from core import config, project  # noqa: E402

SAMPLE_RATE = 24000
BACKENDS = {
    "edge": {"hint": "pip install edge-tts（免费线上，无需密钥）"},
    "qwen3tts": {"hint": "配置 config tts.qwen3tts.python / models_dir（本地 Qwen3-TTS）"},
    "bailian": {"hint": "云端百炼声音复刻 + TTS（要密钥，按量计费；先跑最小调用验证）"},
}


def find_backend(wd, meta, voice_cfg, override):
    return (override or meta.get("voice_backend") or (voice_cfg.get("backend") or "").strip()
            or config.get("tts.backend") or "edge")


def check_prereqs(wd, backend_id, voice_cfg):
    if not project.copy_locked(wd):
        _cli.fail(_cli.NEED_USER, "文案尚未锁定：先完成 script 审稿")
    if backend_id not in BACKENDS:
        _cli.fail(_cli.USAGE, "未知后端：%s（可选：%s）" % (backend_id, "、".join(BACKENDS)))
    if not find_ffmpeg():
        _cli.fail(_cli.DEPS, "缺 ffmpeg：合成拼接需要（安装 ffmpeg 或 pip install imageio-ffmpeg）")
    if backend_id == "edge":
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            _cli.fail(_cli.DEPS, "后端 edge 缺依赖：%s" % BACKENDS["edge"]["hint"])
    elif backend_id == "qwen3tts":
        py = config.get("tts.qwen3tts.python") or ""
        models = config.get("tts.qwen3tts.models_dir") or ""
        if not py or not Path(py).is_file():
            _cli.fail(_cli.DEPS, "qwen3tts 缺解释器：python scripts/config.py set tts.qwen3tts.python <venv python>")
        if not models or not Path(models).is_dir():
            _cli.fail(_cli.DEPS, "qwen3tts 缺模型目录：python scripts/config.py set tts.qwen3tts.models_dir <pretrained_models>")
        if not (Path(models) / ("Qwen3-TTS-12Hz-1.7B-%s" % (config.get("tts.qwen3tts.model") or "Base"))).is_dir():
            _cli.fail(_cli.DEPS, "qwen3tts 找不到模型目录：%s" % models)
        if (voice_cfg.get("mode") or "clone") == "clone" and not voice_cfg.get("ref"):
            _cli.fail(_cli.NEED_USER, "qwen3tts 克隆模式需要参考音频：品牌包 voice.json 的 ref 填样本 wav 路径")
    elif backend_id == "bailian":
        if not shutil.which("bailian-tts"):
            _cli.fail(_cli.DEPS, "后端 bailian 缺依赖 bailian-tts：%s" % BACKENDS["bailian"]["hint"])


def split_sentences(wd):
    data = json.loads((wd / "script.json").read_text(encoding="utf-8"))
    sentences = [s for s in data.get("sentences", []) if s.strip()]
    if not sentences:
        _cli.fail(_cli.ERROR, "script.json 没有句子：先跑 script 阶段")
    return sentences


def wav_seconds(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def normalize_wav(ffmpeg, src, dst):
    r = subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
                        "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(dst)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not dst.is_file() or dst.stat().st_size <= 44:
        _cli.fail(_cli.ERROR, "音频转码失败：%s %s" % (src, (r.stderr or "")[:200]))


def estimate_words(text, dur):
    """没有 ASR 时按字符/词长把整句时长分配给词。"""
    tokens = re.findall(r"[A-Za-z0-9]+(?:['\-][A-Za-z0-9]+)*|[\u4e00-\u9fff]", text)
    if not tokens:
        return []
    weights = [max(1, len(t)) for t in tokens]
    total = float(sum(weights))
    out, t = [], 0.0
    for tok, w in zip(tokens, weights):
        d = dur * w / total
        out.append({"start": round(t, 3), "end": round(min(dur, t + d), 3), "text": tok})
        t += d
    return out


async def _edge_one(text, voice, rate, mp3_path):
    import edge_tts
    words = []
    c = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with open(mp3_path, "wb") as f:
        async for chunk in c.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"start": round(start, 3),
                              "end": round(start + chunk["duration"] / 1e7, 3),
                              "text": chunk["text"]})
    return words


def synth_edge(sentences, seg_dir, ffmpeg, voice_cfg):
    import edge_tts
    voice = voice_cfg.get("voice") or config.get("tts.edge.voice") or "zh-CN-XiaoxiaoNeural"
    rate = voice_cfg.get("rate") or config.get("tts.edge.rate") or "+0%"
    result = []
    for i, text in enumerate(sentences):
        mp3 = seg_dir / ("seg-%03d.mp3" % i)
        wav = seg_dir / ("seg-%03d.wav" % i)
        words, last = [], None
        for _ in range(3):
            try:
                words = asyncio.run(_edge_one(text, voice, rate, mp3))
                if mp3.is_file() and mp3.stat().st_size > 1000:
                    break
            except Exception as e:  # noqa: BLE001
                last = e
        if not mp3.is_file() or mp3.stat().st_size <= 1000:
            _cli.fail(_cli.REMOTE_FAILED, "edge-tts 合成失败：%s（%s）" % (last, text[:20]))
        normalize_wav(ffmpeg, mp3, wav)
        mp3.unlink(missing_ok=True)
        dur = wav_seconds(wav)
        if words:
            words = [{"start": w["start"], "end": min(w["end"], round(dur, 3)), "text": w["text"]} for w in words]
            alignment = "word-boundary"
        else:
            words = estimate_words(text, dur)
            alignment = "estimated"
        result.append({"wav": wav, "duration": dur, "words": words, "alignment": alignment})
    return result


def synth_qwen3tts(sentences, seg_dir, ffmpeg, voice_cfg):
    py = config.get("tts.qwen3tts.python")
    models = config.get("tts.qwen3tts.models_dir")
    kind = config.get("tts.qwen3tts.model") or "Base"
    model_dir = str(Path(models) / ("Qwen3-TTS-12Hz-1.7B-%s" % kind))
    jobs = [{"text": text, "out": str(seg_dir / ("seg-%03d.raw.wav" % i))} for i, text in enumerate(sentences)]
    ref = voice_cfg.get("ref") or ""
    manifest = {
        "model_dir": model_dir, "model_type": kind, "device": config.get("tts.qwen3tts.device") or "cuda:0",
        "language": config.get("tts.qwen3tts.language") or "Chinese",
        "seed": int(voice_cfg.get("seed") or config.get("tts.qwen3tts.seed") or 29),
        "ref_audio": str(Path(ref).expanduser().resolve()) if ref else "",
        "ref_text": voice_cfg.get("ref_text") or "",
        "instruct": voice_cfg.get("desc") or voice_cfg.get("instruct") or "",
        "speaker": voice_cfg.get("speaker") or "", "jobs": jobs,
    }
    mpath = seg_dir.parent / "_qwen_manifest.json"
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    worker = Path(__file__).resolve().parent / "qwen3tts_worker.py"
    r = subprocess.run([py, str(worker), "--manifest", str(mpath)])
    if r.returncode != 0:
        _cli.fail(_cli.REMOTE_FAILED, "qwen3tts 合成失败（exit %d）：%s" % (r.returncode, manifest["model_dir"]))
    result = []
    for i, text in enumerate(sentences):
        raw = Path(jobs[i]["out"])
        wav = seg_dir / ("seg-%03d.wav" % i)
        if not raw.is_file():
            _cli.fail(_cli.ERROR, "qwen3tts 没有产出第 %d 句音频：%s" % (i, raw))
        normalize_wav(ffmpeg, raw, wav)
        raw.unlink(missing_ok=True)
        dur = wav_seconds(wav)
        result.append({"wav": wav, "duration": dur, "words": estimate_words(text, dur), "alignment": "estimated"})
    return result


def synth_bailian(sentences, seg_dir, ffmpeg, voice_cfg):
    voice = voice_cfg.get("voice") or voice_cfg.get("voice_id") or "default"
    result = []
    for i, text in enumerate(sentences):
        wav = seg_dir / ("seg-%03d.wav" % i)
        r = subprocess.run(["bailian-tts", text, "--out", str(wav), "--voice", voice],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not wav.is_file() or wav.stat().st_size == 0:
            _cli.fail(_cli.REMOTE_FAILED, "bailian 合成失败：%s" % (r.stderr or r.stdout).strip()[:200])
        dur = wav_seconds(wav)
        result.append({"wav": wav, "duration": dur, "words": estimate_words(text, dur), "alignment": "estimated"})
    return result


def concat_wavs(seg_dir, merged, ffmpeg):
    files = sorted(seg_dir.glob("seg-*.wav"))
    listfile = seg_dir.parent / "_concat.txt"
    listfile.write_text("".join("file '%s'\n" % p.as_posix() for p in files), encoding="utf-8")
    r = subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(listfile), "-af", "volume=-1dB", "-ac", "1", "-ar", str(SAMPLE_RATE),
                        "-c:a", "pcm_s16le", str(merged)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not merged.is_file():
        _cli.fail(_cli.ERROR, "拼接失败：%s" % (r.stderr or "").strip()[:200])


def write_words(sentences, segs, words_path):
    words, segments, offset = [], [], 0.0
    for i, (text, seg) in enumerate(zip(sentences, segs)):
        start = offset
        for w in seg["words"]:
            words.append({"start": round(start + w["start"], 3), "end": round(start + w["end"], 3), "text": w["text"]})
        offset += seg["duration"]
        segments.append({"index": i, "text": text, "start": round(start, 3), "end": round(offset, 3)})
    words_path.write_text(json.dumps(
        {"words": words, "pauses": [], "segments": segments, "total_seconds": round(offset, 3),
         "alignment": segs[0].get("alignment") if segs else "unknown"},
        ensure_ascii=False, indent=1), encoding="utf-8")


def fingerprint(merged):
    h = hashlib.sha256()
    with open(merged, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--backend", default="")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    meta = project.load_meta(wd)
    brand_dir = project.resolve_brand(meta.get("brand"), wd)
    voice_cfg_path = brand_dir / "voice.json" if brand_dir else None
    if not (voice_cfg_path and voice_cfg_path.is_file()):
        _cli.fail(_cli.NEED_USER, "缺少品牌包 voice.json：按 skills/kivi-brand 建包")
    voice_cfg = json.loads(voice_cfg_path.read_text(encoding="utf-8"))
    if voice_cfg.get("ref"):
        ref = Path(voice_cfg["ref"]).expanduser()
        if not ref.is_absolute():
            ref = brand_dir / ref
        voice_cfg["ref"] = str(ref.resolve())
    backend_id = find_backend(wd, meta, voice_cfg, a.backend)
    check_prereqs(wd, backend_id, voice_cfg)
    merged = wd / "out" / "merged.wav"
    if merged.is_file() and (wd / "out" / "words.json").is_file():
        _cli.report(voice_done=True, backend=backend_id, note="产物已存在，跳过合成（pipeline 按产物判断）")
        return
    ffmpeg = find_ffmpeg()
    sentences = split_sentences(wd)
    seg_dir = wd / "out" / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    for old in seg_dir.glob("seg-*"):
        old.unlink()
    if backend_id == "edge":
        segs = synth_edge(sentences, seg_dir, ffmpeg, voice_cfg)
    elif backend_id == "qwen3tts":
        segs = synth_qwen3tts(sentences, seg_dir, ffmpeg, voice_cfg)
    else:
        segs = synth_bailian(sentences, seg_dir, ffmpeg, voice_cfg)
    concat_wavs(seg_dir, merged, ffmpeg)
    write_words(sentences, segs, wd / "out" / "words.json")
    (wd / "out" / "timeline.json").write_text(json.dumps(
        {"segments": [{"index": i, "text": s} for i, s in enumerate(sentences)]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    fp = fingerprint(merged)
    (wd / "out" / "fingerprint.json").write_text(json.dumps({"sha16": fp}), encoding="utf-8")
    project.record_stage(wd, "voice", outputs=["out/merged.wav", "out/words.json", "out/timeline.json"],
                         input_hash=project.copy_sha(wd))
    _cli.report(voice_done=True, backend=backend_id, sentences=len(sentences), fingerprint=fp,
                total_seconds=round(sum(s["duration"] for s in segs), 3),
                alignment=segs[0]["alignment"] if segs else None,
                next="用户选了要听→停下试听；否则 python scripts/pipeline.py avatar --workdir %s" % wd)


if __name__ == "__main__":
    _cli.run(main)
