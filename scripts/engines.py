"""查看引擎列表与可用状态。

  python scripts/engines.py list
  python scripts/engines.py check [engine-id]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import registry  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["list", "check"])
    ap.add_argument("engine", nargs="?")
    a = ap.parse_args()
    if a.command == "list":
        infos = registry.check_all()
        _cli.report(default=registry.default_engine(), engines=infos)
        for i in infos:
            print("%-26s %-10s %-4s avatar=%-5s %s" % (
                i["id"], i["kind"], "OK" if i["ok"] else "MISS", str(i["needs_avatar"]),
                i["upstream"] or "(内置)"))
        return
    entries = []
    if a.engine:
        e = registry.get_engine(a.engine)
        if not e:
            _cli.fail(_cli.USAGE, "未知引擎：%s" % a.engine)
        entries = [e]
    else:
        entries = registry.list_engines()
    infos = [registry.check_engine(e) for e in entries]
    _cli.report(engines=infos)
    bad = [i for i in infos if not i["ok"]]
    for i in infos:
        print("%-26s %s  upstream=%s  missing_bins=%s" % (
            i["id"], "OK" if i["ok"] else "MISS", i["upstream"], i["missing_bins"]))
    if bad:
        _cli.fail(_cli.DEPS, "有 %d 个引擎不可用：%s" % (len(bad), "、".join(i["id"] for i in bad)))


if __name__ == "__main__":
    _cli.run(main)
