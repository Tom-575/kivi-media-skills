"""查看与修改运行时配置（~/.kivi-media/config.json）。

  python scripts/config.py show
  python scripts/config.py get tts.backend
  python scripts/config.py set tts.backend qwen3tts
  python scripts/config.py set avatar.backend longcat
  python scripts/config.py reset
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import config  # noqa: E402


def _parse_value(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["show", "get", "set", "reset"])
    ap.add_argument("key", nargs="?")
    ap.add_argument("value", nargs="?")
    a = ap.parse_args()
    if a.cmd == "show":
        data = config.load()
        _cli.report(config_path=str(config.config_path()), config=data)
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return
    if a.cmd == "get":
        if not a.key:
            _cli.fail(_cli.USAGE, "get 需要 key，例如 tts.backend")
        val = config.get(a.key)
        _cli.report(key=a.key, value=val)
        print(json.dumps(val, ensure_ascii=False))
        return
    if a.cmd == "set":
        if not a.key or a.value is None:
            _cli.fail(_cli.USAGE, "set 需要 key 与 value，例如 set tts.backend qwen3tts")
        data = config.set_value(a.key, _parse_value(a.value))
        _cli.report(key=a.key, value=config.get(a.key), config_path=str(config.config_path()))
        print("%s = %s" % (a.key, json.dumps(config.get(a.key), ensure_ascii=False)))
        return
    if a.cmd == "reset":
        p = config.config_path()
        if p.is_file():
            p.unlink()
        config.ensure_file()
        _cli.report(config_path=str(p), reset=True)
        print("配置已重置为默认值：%s" % p)


if __name__ == "__main__":
    _cli.run(main)
