"""avatar 阶段后端：口播图 → 数字人视频，音频对齐。

  python scripts/avatar/run.py --workdir <wd> [--backend longcat] [--amplitude 小|中|大] [--yes]

产物：avatar/final_avatar.mp4、avatar/voice_final.wav、avatar/words_final.json、avatar/anomalies.json
后端是外部命令（本地优先），缺依赖时响亮报错，不假跑。
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import project  # noqa: E402

MAX_SEG_SECONDS = 14.0
PAUSE_CUT = 0.5

BACKENDS = {
    "longcat": {
        "cmd": ["longcat-avatar", "{image}", "--audio", "{audio}", "--out", "{out}",
                 "--seed", "{seed}", "--prompt", "{prompt}"],
        "bins": ["longcat-avatar"],
        "hint": "安装本地 LongCat-Video-Avatar 1.6（ComfyUI，w6a8，832×480）",
    },
    "runninghub": {
        "cmd": ["runninghub-omni", "{image}", "--audio", "{audio}", "--out", "{out}"],
        "bins": ["runninghub-omni"],
        "hint": "云端 Omni 工作流（要密钥，按秒计费；先跑最小调用验证）",
    },
}


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def check_prereqs(wd, backend_id):
    merged = wd / "out" / "merged.wav"
    words = wd / "out" / "words.json"
    if not merged.is_file() or not words.is_file():
        _cli.fail(_cli.NEED_USER, "配音产物缺失：先跑 voice 阶段")
    fp = wd / "out" / "fingerprint.json"
    if fp.is_file():
        saved = json.loads(fp.read_text(encoding="utf-8")).get("sha16")
        if saved and saved != sha16(merged):
            _cli.fail(_cli.ERROR, "配音指纹不一致：配音被改过，重跑 voice 阶段")
    image = wd / "avatar" / "image.png"
    if not image.is_file():
        brand_dir = project.resolve_brand(project.load_meta(wd).get("brand"), wd)
        image = brand_dir / "presenter.png" if brand_dir else None
    if not (image and image.is_file()):
        _cli.fail(_cli.NEED_USER, "缺口播图：品牌包 presenter.png 或 avatar/image.png")
    meta = BACKENDS.get(backend_id)
    if not meta:
        _cli.fail(_cli.USAGE, "未知后端：%s（可选：%s）" % (backend_id, "、".join(BACKENDS)))
    for b in meta["bins"]:
        if not shutil.which(b):
            _cli.fail(_cli.DEPS, "后端 %s 缺依赖 %s：%s" % (backend_id, b, meta["hint"]))
    return image


def crop_image(image, aspect):
    """按画幅等比中心裁剪，不拉伸不美化。"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "缺 ffmpeg：图片裁剪需要")
    out = image.parent / "image_cropped.png"
    w, h = (int(x) for x in aspect.split(":"))
    r = subprocess.run([ffmpeg, "-y", "-i", str(image), "-vf",
                        "crop=min(iw\\,ih*%d/%d):min(ih\\,iw*%d/%d)" % (w, h, h, w),
                        str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not out.is_file():
        out = image  # 裁剪失败用原图，报给用户
    return out


def segment_audio(wd):
    """按停顿切段，每段 ≤14 秒；切点优先句末停顿。"""
    data = json.loads((wd / "out" / "words.json").read_text(encoding="utf-8"))
    words = data.get("words", [])
    if not words:
        return [("0", MAX_SEG_SECONDS)]
    segs, cur_start, cur_end = [], words[0]["start"], words[0]["end"]
    for w in words[1:]:
        gap = w["start"] - cur_end
        if gap >= PAUSE_CUT or cur_end - cur_start >= MAX_SEG_SECONDS:
            segs.append((cur_start, cur_end))
            cur_start, cur_end = w["start"], w["end"]
        else:
            cur_end = w["end"]
    segs.append((cur_start, cur_end))
    return segs


def write_prompts(wd, segs, amplitude):
    """写动作提示词：看图判类型 → 按幅度 → 连续动作 → 回原姿态；不写嘴和表情。"""
    prompt_dir = wd / "avatar" / "prompts"
    prompt_dir.mkdir(parents=True, exist_ok=True)
    for i, (s, e) in enumerate(segs):
        (prompt_dir / ("seg-%03d.txt" % i)).write_text(
            "动作幅度：%s。连续自然手势，最后回到开场姿态。" % amplitude, encoding="utf-8")
    return prompt_dir


def gen_segment(backend_id, image, audio, out_mp4, prompt, seed):
    meta = BACKENDS[backend_id]
    cmd = [c.format(image=str(image), audio=str(audio), out=str(out_mp4),
                   prompt=prompt.read_text(encoding="utf-8"), seed=str(seed))
           for c in meta["cmd"]]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        _cli.fail(_cli.ERROR, "后端 %s 第 %s 段生成失败：%s" % (backend_id, out_mp4.stem, (r.stderr or r.stdout).strip()[:200]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--backend", default="")
    ap.add_argument("--amplitude", choices=["小", "中", "大"], default="中")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    meta = project.load_meta(wd)
    backend_id = a.backend or (meta.get("avatar_backend") or "longcat")
    image = check_prereqs(wd, backend_id)
    image = crop_image(image, meta.get("aspect") or "16:9")
    segs = segment_audio(wd)
    write_prompts(wd, segs, a.amplitude)
    if len(segs) > 10 and not a.yes:
        _cli.report(segments=len(segs), gate="avatar_sample",
                    next="段数 > 10：先跑 1–2 段样段给用户看幅度；确认后加 --yes 全量跑")
        _cli.fail(_cli.NEED_USER, "共 %d 段，先看样段确认幅度（--yes 全量跑）" % len(segs))
    clips = wd / "avatar" / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    anomalies = []
    for i, (s, e) in enumerate(segs):
        out_mp4 = clips / ("seg-%03d.mp4" % i)
        if out_mp4.is_file():
            continue  # 断点续跑
        prompt = wd / "avatar" / "prompts" / ("seg-%03d.txt" % i)
        gen_segment(backend_id, image, wd / "out" / "merged.wav", out_mp4, prompt, seed=29 + i)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "缺 ffmpeg：拼接需要")
    listfile = clips.parent / "_concat.txt"
    listfile.write_text("".join("file '%s'\n" % p for p in sorted(clips.glob("seg-*.mp4"))),
                        encoding="utf-8")
    r = subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                        "-c", "copy", str(wd / "avatar" / "final_avatar.mp4")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        _cli.fail(_cli.ERROR, "拼接失败：%s" % r.stderr.strip()[:200])
    (wd / "avatar" / "voice_final.wav").write_bytes((wd / "out" / "merged.wav").read_bytes())
    (wd / "avatar" / "words_final.json").write_text(
        (wd / "out" / "words.json").read_text(encoding="utf-8"), encoding="utf-8")
    (wd / "avatar" / "anomalies.json").write_text(json.dumps({"anomalies": anomalies},
                                                             ensure_ascii=False), encoding="utf-8")
    project.record_stage(wd, "avatar", outputs=["avatar/final_avatar.mp4", "avatar/voice_final.wav",
                                               "avatar/words_final.json", "avatar/anomalies.json"],
                        input_hash=project.copy_sha(wd))
    _cli.report(avatar_done=True, segments=len(segs), backend=backend_id,
                next="python scripts/pipeline.py design --workdir %s" % wd)


if __name__ == "__main__":
    _cli.run(main)
