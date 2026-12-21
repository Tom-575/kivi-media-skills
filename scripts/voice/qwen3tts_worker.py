"""Qwen3-TTS 本地合成 worker：由 scripts/voice/run.py 用 qwen3tts 的 venv python 调起。

  <qwen3tts venv python> qwen3tts_worker.py --manifest jobs.json

manifest: {"model_dir": "...", "model_type": "Base|CustomVoice|VoiceDesign", "device": "cuda:0",
           "language": "Chinese", "seed": 29, "ref_audio": "", "ref_text": "", "instruct": "",
           "speaker": "", "jobs": [{"text": "...", "out": "seg-000.wav"}]}
"""
import argparse
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    a = ap.parse_args()
    with open(a.manifest, "r", encoding="utf-8") as f:
        m = json.load(f)

    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    torch.manual_seed(int(m.get("seed", 29)))
    model = Qwen3TTSModel.from_pretrained(
        m["model_dir"], device_map=m.get("device", "cuda:0"), dtype=torch.bfloat16)
    kind = m.get("model_type", "Base")
    lang = m.get("language", "Chinese")
    prompt = None
    if kind == "Base":
        ref_audio = m.get("ref_audio")
        if not ref_audio or not os.path.isfile(ref_audio):
            raise SystemExit("Qwen3-TTS Base 需要参考音频（品牌包 voice.json 的 ref）：%s" % ref_audio)
        ref_text = m.get("ref_text") or ""
        prompt = model.create_voice_clone_prompt(
            ref_audio=ref_audio, ref_text=ref_text or None, x_vector_only_mode=not ref_text)

    for job in m["jobs"]:
        text = job["text"]
        if kind == "Base":
            wavs, sr = model.generate_voice_clone(
                text=text, language=lang, voice_clone_prompt=prompt, non_streaming_mode=True)
        elif kind == "CustomVoice":
            wavs, sr = model.generate_custom_voice(
                text=text, speaker=m.get("speaker") or "Uncle_Fu", language=lang,
                instruct=m.get("instruct") or None)
        else:
            wavs, sr = model.generate_voice_design(
                text=text, instruct=m.get("instruct") or "", language=lang)
        sf.write(job["out"], wavs[0], sr)
        print("ok %s" % job["out"], flush=True)


if __name__ == "__main__":
    main()
