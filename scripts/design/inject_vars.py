"""变量注入：把工程文件里的 {{brand.*}} / {{content.*}} / {{asset.*}} 解析成真实值。

  python scripts/design/inject_vars.py --workdir <wd> [--brand <目录>] [--check]
        [--dir project] [--include-design] [--allow-unresolved]

默认扫描 <wd>/project 下的 html/css/js/svg/json/txt 并就地写回；--check 只检查不写。
有解析不了的占位符直接失败（退出码 1），避免把 {{...}} 渲染进成片。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import read_json, read_text, write_json  # noqa: E402
from core import variables  # noqa: E402

TEXT_SUFFIXES = (".html", ".htm", ".css", ".js", ".mjs", ".svg", ".txt", ".md")
JSON_SUFFIXES = (".json",)


def target_files(wd, subdir, include_design):
    roots = [wd / subdir] if subdir else [wd / "project"]
    if include_design:
        roots.append(wd / "design")
    out = []
    for root in roots:
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            if p.name == "style-template.json":
                continue
            if p.suffix.lower() in TEXT_SUFFIXES + JSON_SUFFIXES:
                out.append(p)
    return out


def inject_file(path, ctx, write=True):
    """返回 (替换的占位符数, 未解析列表)。"""
    raw = read_text(path)
    before = variables.placeholders(raw)
    missing = variables.unresolved(raw, ctx)
    if path.suffix.lower() in JSON_SUFFIXES:
        data = read_json(path, None)
        if data is not None:
            resolved = variables.resolve(data, ctx)
            if write and resolved != data:
                write_json(path, resolved)
            return len(before), missing
    if write and before:
        out = variables.resolve(raw, ctx)
        if out != raw:
            path.write_text(out, encoding="utf-8")
    return len(before), missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--brand", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dir", default="project")
    ap.add_argument("--include-design", action="store_true")
    ap.add_argument("--allow-unresolved", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    if not wd.is_dir():
        _cli.fail(_cli.USAGE, "项目目录不存在：%s" % wd)
    brand_dir = a.brand
    if not brand_dir:
        tpl = read_json(wd / "design" / "style-template.json", {}) or {}
        brand_dir = ((tpl.get("brand") or {}).get("dir") or "")
    ctx = variables.build_context(wd, brand_dir or None)
    files = target_files(wd, a.dir, a.include_design)
    total, unresolved_all = 0, {}
    for p in files:
        missing = variables.unresolved(read_text(p), ctx)
        if missing and not a.allow_unresolved:
            unresolved_all[str(p.relative_to(wd)).replace("\\", "/")] = missing
            continue
        n, _ = inject_file(p, ctx, write=not a.check)
        total += n
    if unresolved_all:
        for f, keys in unresolved_all.items():
            print("  - %s：%s" % (f, ", ".join(keys)), file=sys.stderr)
        if not a.allow_unresolved:
            _cli.report(files=len(files), placeholders=total, unresolved=unresolved_all)
            _cli.fail(_cli.ERROR, "有 %d 个文件存在未解析变量，补齐品牌/文案/素材上下文后重跑" % len(unresolved_all))
    mode = "检查" if a.check else "注入"
    print("%s完成：%d 个文件，%d 处占位符" % (mode, len(files), total))
    _cli.report(files=len(files), placeholders=total, unresolved=unresolved_all, check=a.check,
                next="python scripts/pipeline.py pack --workdir %s" % wd)


if __name__ == "__main__":
    _cli.run(main)
