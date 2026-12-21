"""生图 CLI：按配置调用图像服务（默认未配置；本地 ComfyUI 走 image.comfyui.base_url）。

  python scripts/image/gen.py check
  python scripts/image/gen.py --prompt "一位白衣剑仙立于云海之巅" --out out.png [--model zimage] [--width 1024 --height 576] [--seed 42]

后端配置：
  python scripts/config.py set image.backend comfyui
  python scripts/config.py set image.comfyui.base_url http://127.0.0.1:8191
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import config  # noqa: E402


def http_json(url, data=None, timeout=30):
    req = urllib.request.Request(url)
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(data).encode("utf-8")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def require_backend():
    backend = (config.get("image.backend") or "").strip()
    if not backend:
        _cli.fail(_cli.NEED_USER, "图像后端未配置（默认空）：python scripts/config.py set image.backend comfyui")
    if backend != "comfyui":
        _cli.fail(_cli.USAGE, "未知图像后端：%s（当前支持 comfyui）" % backend)
    base = (config.get("image.comfyui.base_url") or "").strip().rstrip("/")
    if not base:
        _cli.fail(_cli.NEED_USER, "缺图像服务地址：python scripts/config.py set image.comfyui.base_url http://127.0.0.1:8191")
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", choices=["check", "generate"], default="generate")
    ap.add_argument("--prompt")
    ap.add_argument("--out")
    ap.add_argument("--model", default="")
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()
    base = require_backend()
    if a.command == "check":
        try:
            health = http_json(base + "/health")
        except Exception as e:  # noqa: BLE001
            _cli.fail(_cli.REMOTE_FAILED, "图像服务未就绪（%s）：确认已启动 %s" % (e, base))
        _cli.report(backend="comfyui", base_url=base, health=health)
        print(json.dumps(health, ensure_ascii=False, indent=1))
        return
    if not a.prompt or not a.out:
        _cli.fail(_cli.USAGE, "需要 --prompt 与 --out")
    model = a.model or config.get("image.comfyui.model") or "zimage"
    body = {"prompt": a.prompt, "model": model}
    if a.width:
        body["width"] = a.width
    if a.height:
        body["height"] = a.height
    if a.seed is not None:
        body["seed"] = a.seed
    try:
        sub = http_json(base + "/v1/generate", body)
    except Exception as e:  # noqa: BLE001
        _cli.fail(_cli.REMOTE_FAILED, "提交生图失败（%s）：确认服务已启动 %s" % (e, base))
    pid = sub.get("prompt_id")
    if not pid:
        _cli.fail(_cli.REMOTE_FAILED, "提交生图失败：%s" % str(sub)[:200])
    deadline = time.time() + a.timeout
    while time.time() < deadline:
        res = http_json("%s/v1/result/%s" % (base, pid))
        st = res.get("status")
        if st == "success":
            images = res.get("images") or []
            if not images:
                _cli.fail(_cli.REMOTE_FAILED, "生成成功但没有图片：%s" % str(res)[:200])
            url = images[0]["url"]
            out = Path(a.out).expanduser().resolve()
            out.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(base + url, timeout=120) as r:
                out.write_bytes(r.read())
            _cli.report(image=str(out), model=model, prompt_id=pid, bytes=out.stat().st_size)
            print("已生成：%s" % out)
            return
        if st == "error":
            _cli.fail(_cli.REMOTE_FAILED, "生成失败：%s" % str(res.get("error"))[:300])
        time.sleep(2)
    _cli.fail(_cli.REMOTE_FAILED, "生图超时（%ss）：%s" % (a.timeout, pid))


if __name__ == "__main__":
    _cli.run(main)
