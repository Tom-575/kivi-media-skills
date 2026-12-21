"""运行时配置：默认值 + ~/.kivi-media/config.json + 环境变量覆盖。

默认：TTS 走免费线上 edge-tts；数字人/生图/视频后端留空，由用户自己配置。
"""
import copy
import json
import os
from pathlib import Path

from _util import write_json

DEFAULTS = {
    "tts": {
        "backend": "edge",
        "edge": {"voice": "zh-CN-XiaoxiaoNeural", "rate": "+0%"},
        "qwen3tts": {"python": "", "models_dir": "", "model": "Base", "device": "cuda:0", "seed": 29, "language": "Chinese"},
    },
    "avatar": {
        "backend": "",
        "longcat": {"server": "http://127.0.0.1:8188", "comfy_dir": "", "model": "w6a8",
                    "width": 768, "height": 512, "seed": 29, "timeout": 3600},
    },
    "image": {
        "backend": "",
        "comfyui": {"base_url": "", "model": "zimage"},
    },
    "video": {"backend": ""},
    "brand": {"default": ""},
}

# 环境变量优先于 config.json；路径类变量用于换机器或临时覆盖。
ENV = {
    "tts.backend": "KIVI_TTS_BACKEND",
    "tts.edge.voice": "KIVI_TTS_VOICE",
    "tts.qwen3tts.python": "KIVI_QWEN3TTS_PYTHON",
    "tts.qwen3tts.models_dir": "KIVI_QWEN3TTS_MODELS_DIR",
    "avatar.backend": "KIVI_AVATAR_BACKEND",
    "avatar.longcat.server": "KIVI_LONGCAT_SERVER",
    "avatar.longcat.comfy_dir": "KIVI_LONGCAT_COMFY_DIR",
    "image.backend": "KIVI_IMAGE_BACKEND",
    "image.comfyui.base_url": "KIVI_IMAGE_URL",
    "video.backend": "KIVI_VIDEO_BACKEND",
}


def config_path():
    from core import project
    return project.workspace_root() / "config.json"


def _merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    p = config_path()
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8")) or {}
        except ValueError:
            data = {}
    return _merge(DEFAULTS, data)


def _lookup(data, dotted):
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def get(dotted, default=None):
    env_name = ENV.get(dotted)
    if env_name and os.environ.get(env_name, "").strip():
        return os.environ[env_name].strip()
    v = _lookup(load(), dotted)
    return default if v is None else v


def set_value(dotted, value):
    p = config_path()
    data = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8")) or {}
        except ValueError:
            data = {}
    parts = dotted.split(".")
    cur = data
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value
    write_json(p, data)
    return load()


def ensure_file():
    """config.json 不存在时写入默认值；已存在不动。"""
    p = config_path()
    if not p.is_file():
        write_json(p, DEFAULTS)
        return True
    return False
