"""查看、检查、安装引擎。

  python scripts/engines.py list
  python scripts/engines.py check [engine-id]
  python scripts/engines.py install [engine-id ...] [--source <本地仓库目录>] [--force]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import registry  # noqa: E402


def cmd_install(a):
    ids = a.engines or registry.default_install()
    source = a.source or None
    rows, failed = [], []
    for eid in ids:
        entry = registry.get_engine(eid)
        if not entry:
            failed.append(eid)
            print("未知引擎：%s" % eid)
            continue
        try:
            row = registry.install_engine(entry, source=source, force=a.force)
        except Exception as e:  # noqa: BLE001
            failed.append(eid)
            row = {"id": eid, "status": "failed", "detail": str(e)}
            print("安装失败 %s：%s" % (eid, e))
        rows.append(row)
        if row["status"] != "failed":
            print("%-26s %-10s %s" % (eid, row["status"], row.get("path") or row.get("detail") or ""))
    infos = [registry.check_engine(registry.get_engine(i)) for i in ids if registry.get_engine(i)]
    _cli.report(installed=rows, engines=infos,
                next="python scripts/engines.py list 复查；缺依赖按输出提示安装")
    if failed:
        _cli.fail(_cli.DEPS, "有 %d 个引擎没装上：%s" % (len(failed), "、".join(failed)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["list", "check", "install"])
    ap.add_argument("engine", nargs="?")
    ap.add_argument("engines", nargs="*")
    ap.add_argument("--source", help="本地上游仓库目录（里面是 <repo> 子目录）；不给则按 registry 的 url git clone")
    ap.add_argument("--force", action="store_true", help="已安装也重装")
    a = ap.parse_args()
    if a.engine:
        a.engines = [a.engine] + a.engines
    if a.command == "install":
        cmd_install(a)
        return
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
