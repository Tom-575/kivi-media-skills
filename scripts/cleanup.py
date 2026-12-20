"""清理项目里可免费重新生成的文件。默认只预览，加 --yes 才删。

  python scripts/cleanup.py --workdir <wd>
  python scripts/cleanup.py --workdir <wd> --yes

会删：qc/、design/stills/、avatar/sheets/、avatar/qa/、package/out/ 里除 main.mp4 之外的产物。
从不删：copy.txt、script.json、out/、avatar/final_avatar.mp4、design/storyboard.json、package/src、final/、PRODUCTION_LOG.md。
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402

REGENERABLE_DIRS = ["qc", "design/stills", "avatar/sheets", "avatar/qa"]


def path_size(p):
    if p.is_file():
        return p.stat().st_size
    total = 0
    for f in p.rglob("*"):
        if f.is_file():
            total += f.stat().st_size
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    if not wd.is_dir():
        _cli.fail(_cli.USAGE, "项目目录不存在：%s" % wd)
    targets = []
    for rel in REGENERABLE_DIRS:
        p = wd / rel
        if p.exists():
            targets.append(p)
    pkg_out = wd / "package" / "out"
    if pkg_out.is_dir():
        for f in sorted(pkg_out.iterdir()):
            if f.name == "main.mp4":
                continue
            targets.append(f)
    items = [{"path": str(t.relative_to(wd)).replace("\\", "/"), "bytes": path_size(t)} for t in targets]
    freed = sum(i["bytes"] for i in items)
    if a.yes:
        for t in targets:
            if t.is_dir():
                shutil.rmtree(t, ignore_errors=True)
            elif t.exists():
                t.unlink()
    _cli.report(workdir=str(wd), preview=not a.yes, items=items,
                freed_bytes=freed if a.yes else 0,
                next="已清理可免费重生成的文件" if a.yes else "确认后加 --yes 执行清理")
    print("%s %d 项，%.1f MB" % ("已清理" if a.yes else "可清理", len(items), freed / 1e6))
    for i in items:
        print("  %s (%.1f MB)" % (i["path"], i["bytes"] / 1e6))


if __name__ == "__main__":
    _cli.run(main)
