"""校验 design/STYLE.md：五节齐全、无占位符、分章画面含画面/动效/素材三行。

  python scripts/design/validate_style.py --workdir <wd> [--json]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import style_doc  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir")
    ap.add_argument("--file")
    a = ap.parse_args()
    if not a.workdir and not a.file:
        _cli.fail(_cli.USAGE, "需要 --workdir 或 --file")
    path = Path(a.file).expanduser() if a.file else Path(a.workdir).expanduser().resolve() / "design" / "STYLE.md"
    if not path.is_file():
        _cli.report(style=str(path), valid=False, errors=["找不到 STYLE.md"])
        _cli.fail(_cli.NEED_USER, "缺少 design/STYLE.md：按 skills/kivi-design/SKILL.md 与 references/style-template.md 填写")
    errors = style_doc.check_file(path)
    # 禁止把持续扫描条/持续遮罩写成正面动效
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        low = line.strip()
        if not low or any(w in low for w in ("禁止", "不用", "不得", "无", "避免", "不要")):
            continue
        if any(w in low for w in ("持续扫描", "扫描条", "扫描线", "持续遮罩", "全程遮罩", "半屏阴影")):
            errors.append("检测到疑似持续扫描条/持续遮罩/半屏阴影：%s" % low[:80])
    _cli.report(style=str(path), valid=not errors, errors=errors,
                next="补齐 STYLE.md 后重跑；通过后出静帧/样段等用户确认")
    print("STYLE.md 校验：错误 %d" % len(errors))
    for e in errors:
        print("  [错误] " + e)
    if errors:
        _cli.fail(_cli.ERROR, "STYLE.md 校验未通过：%s" % "；".join(errors[:5]))


if __name__ == "__main__":
    _cli.run(main)
