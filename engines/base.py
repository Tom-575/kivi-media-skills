"""引擎适配器公共骨架：check / plan 已实现，build / preview / render / qc 留给各引擎接入。"""
import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
if str(SKILL_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import _cli  # noqa: E402
from core import registry  # noqa: E402
from core import storyboard as sb  # noqa: E402


class Adapter:
    def __init__(self, engine_id):
        self.id = engine_id
        self.entry = registry.get_engine(engine_id) or {"id": engine_id}

    def check(self, args):
        info = registry.check_engine(self.entry)
        _cli.report(engine=self.id, available=info["ok"], upstream=info["upstream"],
                    missing_bins=info["missing_bins"], provides=info["provides"])
        if not info["ok"]:
            _cli.fail(_cli.DEPS, "引擎 %s 不可用：上游=%s，缺依赖=%s" % (self.id, info["upstream"], info["missing_bins"]))
        print("引擎 %s 可用：%s" % (self.id, info["upstream"] or "(内置)"))

    def _storyboard_path(self, args):
        if getattr(args, "storyboard", None):
            return Path(args.storyboard)
        if not getattr(args, "workdir", None):
            _cli.fail(_cli.USAGE, "需要 --workdir 或 --storyboard")
        return Path(args.workdir) / "design" / "storyboard.json"

    def plan(self, args):
        p = self._storyboard_path(args)
        if not p.is_file():
            _cli.fail(_cli.ERROR, "找不到 storyboard：%s（先运行 pipeline.py design --workdir <wd>）" % p)
        data = sb.load_storyboard(p)
        copy_path = Path(args.workdir) / "copy.txt" if getattr(args, "workdir", None) else None
        engine_for_check = self.id if self.entry.get("kind") == "render" else None
        errors, warnings = sb.validate(data, engine_id=engine_for_check, copy_path=copy_path)
        _cli.report(engine=self.id, storyboard=str(p), scenes=len(data.get("scenes", [])),
                    valid=not errors, errors=errors, warnings=warnings,
                    next="python engines/%s/adapter.py build --workdir <wd>" % self.id)
        if errors:
            _cli.fail(_cli.ERROR, "分镜校验失败：%s" % "；".join(errors[:5]))
        print("分镜校验通过：%d 个场景，%d 条提醒" % (len(data.get("scenes", [])), len(warnings)))

    def _not_wired(self, action, args):
        ref = self.entry.get("reference", "references/engines/%s.md" % self.id)
        _cli.report(engine=self.id, action=action, wired=False, reference=ref,
                    next="按 %s 接入上游脚本，在 engines/%s/adapter.py 实现 %s" % (ref, self.id, action))
        _cli.fail(_cli.ERROR, "引擎 %s 的 %s 适配尚未接入：见 %s" % (self.id, action, ref))

    def build(self, args):
        self._not_wired("build", args)

    def preview(self, args):
        self._not_wired("preview", args)

    def render(self, args):
        self._not_wired("render", args)

    def qc(self, args):
        self._not_wired("qc", args)


def run_adapter(adapter):
    def main():
        ap = argparse.ArgumentParser(prog="adapter:%s" % adapter.id)
        ap.add_argument("command", choices=["check", "plan", "build", "preview", "render", "qc"])
        ap.add_argument("--workdir")
        ap.add_argument("--storyboard")
        args = ap.parse_args()
        getattr(adapter, args.command)(args)

    _cli.run(main)
