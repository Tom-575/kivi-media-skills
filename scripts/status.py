"""看项目走到哪一步、下一步做什么。不联网、不改文件。

  python scripts/status.py                       # 最近一个项目
  python scripts/status.py --workdir <wd>
  python scripts/status.py --list                # 所有项目
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from core import project  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", "--dir", dest="workdir")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        rows = project.list_projects()
        _cli.report(projects=rows)
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    wd = a.workdir or project.latest_workdir()
    if not wd:
        _cli.fail(_cli.USAGE, "还没有项目：先运行 python scripts/pipeline.py init")
    wd = Path(wd).expanduser().resolve()
    if not wd.is_dir():
        _cli.fail(_cli.USAGE, "项目目录不存在：%s" % wd)
    st = project.stage_status(wd)
    _cli.report(**st)
    print(json.dumps(st, ensure_ascii=False, indent=1))
    print("\n下一步：%s" % st["next"])


if __name__ == "__main__":
    _cli.run(main)
