"""小工具：哈希、JSON 读写、文本归一化、媒体时长。只用标准库。"""
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def sha256_file(path, n=64):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def sha256_text(text, n=64):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


_PUNCT_RE = re.compile(r"[\s\u3000-\u303f\uff00-\uffef!-/:-@\[-`{-~，。！？；：、""''（）【】《》…—·]+")


def normalize_text(text):
    """去掉空白与标点，用于口播原话的包含匹配。"""
    return _PUNCT_RE.sub("", text or "").lower()


def find_ffmpeg():
    """PATH 里的 ffmpeg，否则退回 imageio-ffmpeg 自带的二进制。"""
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def media_seconds(path):
    """用 ffmpeg 读容器时长（秒）；没有 ffmpeg 或读不到返回 None。"""
    exe = find_ffmpeg()
    if not exe or not os.path.isfile(path):
        return None
    try:
        r = subprocess.run([exe, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
    except Exception:
        return None
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None
