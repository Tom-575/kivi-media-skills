"""API 密钥与后端配置：盘点、写入、验证。密钥只落 ~/.kivi-media/keys.json（工作区级，不进项目目录与 git）。

  python scripts/keys.py audit                    # 哪些后端要 key、已配/缺
  python scripts/keys.py set <backend> --from-env  # 从环境变量写 key（调用方已把密钥放进 env）
  python scripts/keys.py set <backend> --value XXX # 直接写入（调用方已持有明文，不回显）
  python scripts/keys.py list                      # 已配置后端（只报名字，不报值）

环境变量优先于 keys.json：DSH_SECRET_<NAME> 覆盖同名后端。
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import project  # noqa: E402

# 后端清单：新增云端后端在此加一行（name/env/说明），skill 与文档引用本表。
BACKENDS = {
    "tts": {"env": "KIVI_TTS_API_KEY", "note": "配音云端后端（默认 edge 免费线上与本地 qwen3tts 都不需要）"},
    "avatar": {"env": "KIVI_AVATAR_API_KEY", "note": "数字人视频生成（本地后端不需要）"},
    "image": {"env": "KIVI_IMAGE_API_KEY", "note": "图像生成 gpt-image-2 / ComfyUI 之外的云端后端"},
    "video": {"env": "KIVI_VIDEO_API_KEY", "note": "云端视频生成（文生视频类后端）"},
    "search": {"env": "KIVI_SEARCH_API_KEY", "note": "素材采集外部搜索 API（aihot 匿名不需要）"},
    "pexels": {"env": "PEXELS_API_KEY", "note": "Pexels 图库（官方已暂停发放新 key，仅存量 key 可用）"},
    "pixabay": {"env": "PIXABAY_API_KEY", "note": "Pixabay 免费图库（空条目降级 b-roll）"},
    "coverr": {"env": "COVERR_API_KEY", "note": "Coverr 免费视频图库（空条目降级 b-roll）"},
}


def keys_file():
    return project.workspace_root() / "keys.json"


def load_keys():
    f = keys_file()
    if not f.is_file():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8")) or {}
    except ValueError:
        return {}


def env_key(backend):
    meta = BACKENDS.get(backend)
    if not meta:
        return None
    v = os.environ.get(meta["env"], "").strip()
    return v or None


def audit():
    keys = load_keys()
    rows = []
    for bid, meta in BACKENDS.items():
        v = env_key(bid)
        src = "env:" + meta["env"] if v else ("keys.json" if bid in keys else None)
        rows.append({"backend": bid, "note": meta["note"], "env": meta["env"],
                     "configured": bool(v or bid in keys), "source": src})
    missing = [r["backend"] for r in rows if not r["configured"]]
    _cli.report(backends=rows, missing=missing,
                next="缺的后端按需 set；本地后端（默认 TTS/数字人/图像）不需要 key" if missing else "全部云端后端已配置（或全部走本地）")
    print(json.dumps(rows, ensure_ascii=False, indent=1))


def do_set(args):
    meta = BACKENDS.get(args.backend)
    if not meta:
        _cli.fail(_cli.USAGE, "未知后端：%s（可选：%s）" % (args.backend, "、".join(BACKENDS)))
    value = args.value
    if args.from_env:
        value = env_key(args.backend)
        if not value:
            _cli.fail(_cli.NEED_USER, "环境变量 %s 为空" % meta["env"])
    if not value:
        _cli.fail(_cli.NEED_USER, "需要 --value 或 --from-env")
    keys = load_keys()
    keys[args.backend] = {"api_key": value, "set_at": _util_now()}
    f = keys_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keys, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    _cli.report(backend=args.backend, configured=True, source="keys.json",
                next="跑一次该后端最小调用验证；audit 可复查")


def _util_now():
    from _util import now_iso
    return now_iso()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["audit", "set", "list"])
    ap.add_argument("backend", nargs="?")
    ap.add_argument("--value")
    ap.add_argument("--from_env", action="store_true", dest="from_env")
    a = ap.parse_args()
    if a.cmd == "audit":
        audit()
    elif a.cmd == "list":
        keys = load_keys()
        rows = [{"backend": b, "configured": b in keys} for b in keys]
        _cli.report(configured=rows)
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    elif a.cmd == "set":
        if not a.backend:
            _cli.fail(_cli.USAGE, "set 需要后端名：%s" % "、".join(BACKENDS))
        do_set(a)


if __name__ == "__main__":
    _cli.run(main)
