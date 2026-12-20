"""voice 阶段后端：把锁定文案合成配音 + 逐词时间。

  python scripts/voice/run.py --workdir <wd> [--backend qwen3tts] [--yes]

产物：out/merged.wav、out/words.json、out/timeline.json、out/fingerprint.json
后端是外部命令（本地优先），缺依赖时响亮报错，不假跑。
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import project  # noqa: E402

# 后端命令模板：{sentence} 文本、{out} wav 路径、{voice} 音色参数。缺命令即缺依赖。
BACKENDS = {
    "qwen3tts": {
        "cmd": ["qwen3tts", "{sentence}", "--out", "{out}", "--voice", "{voice}"],
        "bins": ["qwen3tts"],
        "hint": "安装本地 Qwen3-TTS Base（克隆参考原声，默认种子 29）",
    },
    "voxcpm2": {
        "cmd": ["voxcpm2", "{sentence}", "--out", "{out}", "--voice", "{voice}"],
        "bins": ["voxcpm2"],
        "hint": "安装本地 VoxCPM2（音色设计或克隆）",
    },
    "bailian": {
        "cmd": ["bailian-tts", "{sentence}", "--out", "{out}", "--voice", "{voice}"],
        "bins": ["bailian-tts"],
        "hint": "云端百炼声音复刻 + TTS（要密钥，按量计费；先跑最小调用验证）",
    },
}


def check_prereqs(wd, backend_id):
    if not project.copy_locked(wd):
        _cli.fail(_cli.NEED_USER, "文案尚未锁定：先完成 script 审稿")
    brand_dir = project.resolve_brand(project.load_meta(wd).get("brand"), wd)
    voice_cfg = brand_dir / "voice.json" if brand_dir else None
    if not (voice_cfg and voice_cfg.is_file()):
        _cli.fail(_cli.NEED_USER, "缺少品牌包 voice.json：按 skills/kivi-brand 建包")
    meta = BACKENDS.get(backend_id)
    if not meta:
        _cli.fail(_cli.USAGE, "未知后端：%s（可选：%s）" % (backend_id, "、".join(BACKENDS)))
    for b in meta["bins"]:
        if not shutil.which(b):
            _cli.fail(_cli.DEPS, "后端 %s 缺依赖 %s：%s" % (backend_id, b, meta["hint"]))


def split_sentences(wd):
    data = json.loads((wd / "script.json").read_text(encoding="utf-8"))
    sentences = [s for s in data.get("sentences", []) if s.strip()]
    if not sentences:
        _cli.fail(_cli.ERROR, "script.json 没有句子：先跑 script 阶段")
    return sentences


def synth_sentence(backend_id, sentence, out_wav, voice_arg):
    meta = BACKENDS[backend_id]
    cmd = [c.format(sentence=sentence, out=str(out_wav), voice=voice_arg) for c in meta["cmd"]]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out_wav.is_file() or out_wav.stat().st_size == 0:
        _cli.fail(_cli.ERROR, "后端 %s 合成失败：%s" % (backend_id, (r.stderr or r.stdout).strip()[:200]))


def concat_wavs(seg_dir, merged):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "缺 ffmpeg：合成拼接需要（安装并加入 PATH）")
    listfile = seg_dir.parent / "_concat.txt"
    lines = ["file '%s'" % p for p in sorted(seg_dir.glob("seg-*.wav"))]
    listfile.write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                        "-c", "copy", str(merged)], capture_output=True, text=True)
    if r.returncode != 0:
        _cli.fail(_cli.ERROR, "拼接失败：%s" % r.stderr.strip()[:200])


def align_words(merged, words_path):
    """本地 ASR 取词级时间戳；缺 whisper 时响亮报错。"""
    whisper = shutil.which("whisper")
    if not whisper:
        _cli.fail(_cli.DEPS, "缺 whisper：逐词对齐需要（pip install openai-whisper 或系统 whisper）")
    r = subprocess.run([whisper, str(merged), "--output_format", "json", "--output_dir", str(merged.parent)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    src = merged.with_suffix(".json")
    if r.returncode != 0 or not src.is_file():
        _cli.fail(_cli.ERROR, "ASR 对齐失败：%s" % (r.stderr or r.stdout).strip()[:200])
    data = json.loads(src.read_text(encoding="utf-8"))
    words = [{"start": s.get("start"), "end": s.get("end"), "text": s.get("text", "")}
             for seg in data.get("segments", []) for s in seg.get("words", [])]
    words_path.write_text(json.dumps({"words": words, "pauses": [], "segments": [],
                                      "total_seconds": data.get("duration", 0)},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    src.unlink(missing_ok=True)


def fingerprint(merged):
    import hashlib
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
    backend_id = a.backend or (meta.get("voice_backend") or "qwen3tts")
    check_prereqs(wd, backend_id)
    merged = wd / "out" / "merged.wav"
    if merged.is_file() and (wd / "out" / "words.json").is_file():
        _cli.report(voice_done=True, note="产物已存在，跳过合成（pipeline 按产物判断）")
        return
    brand_dir = project.resolve_brand(meta.get("brand"), wd)
    voice_cfg = json.loads((brand_dir / "voice.json").read_text(encoding="utf-8"))
    voice_arg = voice_cfg.get("voice") or voice_cfg.get("voice_id") or "default"
    sentences = split_sentences(wd)
    seg_dir = wd / "out" / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(sentences):
        out_wav = seg_dir / ("seg-%03d.wav" % i)
        synth_sentence(backend_id, s, out_wav, voice_arg)
    concat_wavs(seg_dir, merged)
    align_words(merged, wd / "out" / "words.json")
    (wd / "out" / "timeline.json").write_text(json.dumps(
        {"segments": [{"index": i, "text": s} for i, s in enumerate(sentences)]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    fp = fingerprint(merged)
    (wd / "out" / "fingerprint.json").write_text(json.dumps({"sha16": fp}), encoding="utf-8")
    project.record_stage(wd, "voice", outputs=["out/merged.wav", "out/words.json", "out/timeline.json"],
                        input_hash=project.copy_sha(wd))
    _cli.report(voice_done=True, sentences=len(sentences), fingerprint=fp,
                next="用户选了要听→停下试听；否则 python scripts/pipeline.py avatar --workdir %s" % wd)


if __name__ == "__main__":
    _cli.run(main)
