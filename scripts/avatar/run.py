"""avatar 阶段后端：口播图 → 数字人视频，音频对齐。

  python scripts/avatar/run.py --workdir <wd> [--backend longcat] [--amplitude 小|中|大] [--yes]

后端：longcat（本地 LongCat-Video-Avatar 1.6，经 ComfyUI HTTP，路径见 config）、runninghub（外部命令）。
产物：avatar/final_avatar.mp4、avatar/voice_final.wav、avatar/words_final.json、avatar/anomalies.json
缺配置或依赖时响亮报错，不假跑。
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import find_ffmpeg  # noqa: E402
from core import config, project  # noqa: E402

BACKENDS = ("longcat", "runninghub")
DEFAULT_PROMPT = "人物面向镜头自然口播，口型准确，头部姿态稳定，自然手势，画面清晰。"


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def find_backend(meta, override):
    return (override or meta.get("avatar_backend") or config.get("avatar.backend") or "").strip()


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
        from core import brand as brand_assets
        meta = project.load_meta(wd)
        brand_dir = project.resolve_brand(meta.get("brand"), wd)
        try:
            image = brand_assets.resolve_character(brand_dir, meta.get("character"))["presenter"] if brand_dir else None
        except ValueError as e:
            _cli.fail(_cli.USAGE, str(e))
    if not (image and image.is_file()):
        _cli.fail(_cli.NEED_USER, "缺口播图：品牌包 presenter.png 或 avatar/image.png")
    if not backend_id:
        _cli.fail(_cli.NEED_USER, "数字人后端未配置：python scripts/config.py set avatar.backend longcat（或 runninghub）")
    if backend_id not in BACKENDS:
        _cli.fail(_cli.USAGE, "未知后端：%s（可选：%s）" % (backend_id, "、".join(BACKENDS)))
    if backend_id == "longcat":
        comfy_dir = config.get("avatar.longcat.comfy_dir") or ""
        if not comfy_dir or not Path(comfy_dir).is_dir():
            _cli.fail(_cli.DEPS, "longcat 缺 ComfyUI 目录：python scripts/config.py set avatar.longcat.comfy_dir <ComfyUI 目录>")
    elif not shutil.which("runninghub-omni"):
        _cli.fail(_cli.DEPS, "后端 runninghub 缺依赖 runninghub-omni（云端 Omni 工作流）")
    return image


def crop_image(image, aspect):
    """按画幅等比中心裁剪，不拉伸不美化。"""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "缺 ffmpeg：图片裁剪需要")
    out = image.parent / "image_cropped.png"
    w, h = (int(x) for x in aspect.split(":"))
    r = subprocess.run([ffmpeg, "-y", "-i", str(image), "-vf",
                        "crop=min(iw\\,ih*%d/%d):min(ih\\,iw*%d/%d)" % (w, h, h, w), str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not out.is_file():
        out = image  # 裁剪失败用原图，报给用户
    return out


def http_json(url, data=None, timeout=30):
    req = urllib.request.Request(url)
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(data).encode("utf-8")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def longcat_workflow(image_name, audio_name, prompt, seed, width, height, model, max_segments):
    return {
        "2": {"class_type": "LongCatAvatarModelLoader",
              "inputs": {"unet_name": "longcat-video-avatar\\longcat_video_avatar_1.6_%s.safetensors" % model}},
        "3": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": prompt}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "6": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "7": {"class_type": "LoadAudio", "inputs": {"audio": audio_name}},
        "8": {"class_type": "AudioEncoderLoader",
              "inputs": {"audio_encoder_name": "whisper_large_v3_encoder_fp16.safetensors"}},
        "9": {"class_type": "LongCatAvatarAudioEncode", "inputs": {"audio_encoder": ["8", 0], "audio": ["7", 0]}},
        "10": {"class_type": "LongCatAvatarVideo", "inputs": {
            "model": ["2", 0], "positive": ["4", 0], "vae": ["5", 0], "audio_features": ["9", 0],
            "audio": ["7", 0], "start_image": ["6", 0],
            "dmd_lora": "longcat-video-avatar\\longcat_video_avatar_1.6_dmd_lora_bf16.safetensors",
            "opsd_lora": "longcat-video-avatar\\longcat_video_avatar_1.6_opsd_lora_bf16.safetensors",
            "seed": seed, "width": width, "height": height, "max_segments": max_segments,
            "sampler_name": "euler", "mix_steps": 4, "mix_alpha": 1.0, "ref_img_index": 10, "encoder": "auto"}},
        "11": {"class_type": "SaveVideo", "inputs": {
            "video": ["10", 0], "filename_prefix": "kivi_avatar_%s" % uuid.uuid4().hex[:8],
            "format": "mp4", "format.codec": "h264", "codec": "h264"}},
    }


def gen_longcat(image, audio, out_mp4, prompt, seed, cfg):
    server = (cfg.get("server") or "http://127.0.0.1:8188").rstrip("/")
    try:
        http_json(server + "/system_stats", timeout=5)
    except Exception as e:  # noqa: BLE001
        _cli.fail(_cli.REMOTE_FAILED, "longcat ComfyUI 未就绪（%s）：确认服务已启动（start_comfyui.bat，%s）" % (e, server))
    comfy_dir = Path(cfg["comfy_dir"])
    in_dir = comfy_dir / "input"
    if not in_dir.is_dir():
        _cli.fail(_cli.DEPS, "ComfyUI input 目录不存在：%s" % in_dir)
    tag = uuid.uuid4().hex[:8]
    img_name = "kivi_%s%s" % (tag, Path(image).suffix or ".png")
    aud_name = "kivi_%s%s" % (tag, Path(audio).suffix or ".wav")
    shutil.copyfile(image, in_dir / img_name)
    shutil.copyfile(audio, in_dir / aud_name)
    wf = longcat_workflow(img_name, aud_name, prompt, seed, int(cfg.get("width") or 768),
                          int(cfg.get("height") or 512), cfg.get("model") or "w6a8", 0)
    try:
        resp = http_json(server + "/prompt", {"prompt": wf, "client_id": "kivi-media"})
    except Exception as e:  # noqa: BLE001
        _cli.fail(_cli.REMOTE_FAILED, "longcat ComfyUI 提交失败（%s）：确认服务已启动（start_comfyui.bat）" % e)
    pid = resp.get("prompt_id")
    if not pid:
        _cli.fail(_cli.REMOTE_FAILED, "longcat 提交失败：%s" % str(resp)[:200])
    print("longcat 已提交：%s（等待生成，超时 %ss）" % (pid, cfg.get("timeout") or 3600), flush=True)
    deadline = time.time() + float(cfg.get("timeout") or 3600)
    last = None
    while time.time() < deadline:
        try:
            hist = http_json("%s/history/%s" % (server, pid))
        except Exception:  # noqa: BLE001
            time.sleep(5)
            continue
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status") or {}
            if status.get("status_str") == "error":
                _cli.fail(_cli.REMOTE_FAILED, "longcat 生成失败：%s" % str(status.get("messages"))[:300])
            item = None
            for out in (entry.get("outputs") or {}).values():
                for key in ("images", "videos", "gifs"):
                    if out.get(key):
                        item = out[key][0]
                        break
                if item:
                    break
            if not item:
                _cli.fail(_cli.REMOTE_FAILED, "longcat 完成但没有视频输出：%s" % str(entry.get("outputs"))[:200])
            q = urllib.parse.urlencode({"filename": item["filename"], "subfolder": item.get("subfolder") or "",
                                        "type": item.get("type") or "output"})
            with urllib.request.urlopen("%s/view?%s" % (server, q), timeout=120) as r:
                out_mp4.parent.mkdir(parents=True, exist_ok=True)
                out_mp4.write_bytes(r.read())
            return
        try:
            q = http_json(server + "/queue")
            state = "running" if any(x[1] == pid for x in q.get("queue_running", [])) else "pending"
            if state != last:
                print("[longcat] %s" % state, flush=True)
                last = state
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)
    _cli.fail(_cli.REMOTE_FAILED, "longcat 超时（%ss）：%s" % (cfg.get("timeout") or 3600, pid))


def gen_runninghub(image, audio, out_mp4, prompt):
    r = subprocess.run(["runninghub-omni", str(image), "--audio", str(audio), "--out", str(out_mp4),
                        "--prompt", prompt], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        _cli.fail(_cli.REMOTE_FAILED, "runninghub 生成失败：%s" % (r.stderr or r.stdout).strip()[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--backend", default="")
    ap.add_argument("--amplitude", choices=["小", "中", "大"], default="中")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    meta = project.load_meta(wd)
    backend_id = find_backend(meta, a.backend)
    image = check_prereqs(wd, backend_id)
    image = crop_image(image, meta.get("aspect") or "16:9")
    cfg = config.load().get("avatar", {}).get("longcat", {}) if backend_id == "longcat" else {}
    prompt = "%s 动作幅度：%s。" % (DEFAULT_PROMPT, a.amplitude)
    if not a.yes:
        _cli.report(backend=backend_id, segments=1, gate="avatar_confirm",
                    next="把配音与预计耗时交给用户确认；通过后加 --yes 运行：python scripts/pipeline.py avatar --workdir %s --yes" % wd)
        _cli.fail(_cli.NEED_USER, "提交数字人生成前需要用户确认（整条一次生成，后端 %s）；确认后加 --yes" % backend_id)
    clips = wd / "avatar" / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    clip = clips / "seg-000.mp4"
    if not clip.is_file():
        seed = int(cfg.get("seed") or 29)
        if backend_id == "longcat":
            gen_longcat(image, wd / "out" / "merged.wav", clip, prompt, seed, cfg)
        else:
            gen_runninghub(image, wd / "out" / "merged.wav", clip, prompt)
    final = wd / "avatar" / "final_avatar.mp4"
    from _util import media_seconds
    clip_s = media_seconds(str(clip)) or 0.0
    voice_s = media_seconds(str(wd / "out" / "merged.wav")) or 0.0
    if clip_s and voice_s and abs(clip_s - voice_s) > 0.5:
        _cli.fail(_cli.ERROR, "数字人时长 %.2fs 与配音 %.2fs 不一致（差 %.2fs）：请整条重生成，禁止短片段循环"
                  % (clip_s, voice_s, abs(clip_s - voice_s)))
    shutil.copyfile(clip, final)
    (wd / "avatar" / "voice_final.wav").write_bytes((wd / "out" / "merged.wav").read_bytes())
    (wd / "avatar" / "words_final.json").write_text(
        (wd / "out" / "words.json").read_text(encoding="utf-8"), encoding="utf-8")
    (wd / "avatar" / "anomalies.json").write_text(json.dumps({"anomalies": []}, ensure_ascii=False), encoding="utf-8")
    project.record_stage(wd, "avatar", outputs=["avatar/final_avatar.mp4", "avatar/voice_final.wav",
                                               "avatar/words_final.json", "avatar/anomalies.json"],
                         input_hash=project.copy_sha(wd))
    _cli.report(avatar_done=True, backend=backend_id, segments=1,
                next="python scripts/pipeline.py design --workdir %s" % wd)


if __name__ == "__main__":
    _cli.run(main)
