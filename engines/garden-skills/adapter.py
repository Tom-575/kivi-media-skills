"""garden-skills 工具集引擎：一个上游仓库装齐全部 garden 技能，按需调用各自 SKILL.md。

  python engines/garden-skills/adapter.py check
  python engines/garden-skills/adapter.py tools    # 列出仓库里可用的工具与 SKILL.md 路径
  python engines/garden-skills/adapter.py plan --workdir <wd>
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base import Adapter, _cli  # noqa: E402
from core import registry  # noqa: E402

TOOLS = {
    "motion-showreel": ("render", "代码动效短片（HTML/Canvas/WebGL + 截帧），最长 20 分钟"),
    "sound-studio": ("audio", "音效/BGM 合成、混音、闪避、响度母带"),
    "gpt-image-2": ("asset", "图像生成/编辑（GPT Image 2）"),
    "figure-studio": ("asset", "架构图/流程图/时序图（SVG/HTML/PPTX）"),
    "beautiful-article": ("doc", "单文件 HTML 图文文章（已内置到 skills/beautiful-article）"),
    "web-video-presentation": ("delivery", "点击驱动网页演示（本包同名内置引擎优先）"),
    "web-design-engineer": ("design", "网页/界面设计"),
    "kb-retriever": ("kb", "本地知识库检索"),
}


class GardenAdapter(Adapter):
    def __init__(self):
        super().__init__("garden-skills")

    def tools(self, args):
        up = registry.resolve_upstream(self.entry)
        rows = []
        for name, (kind, desc) in TOOLS.items():
            skill = (up / "skills" / name / "SKILL.md") if up else None
            rows.append({"tool": name, "kind": kind, "desc": desc,
                         "skill": str(skill) if skill and skill.is_file() else None})
        _cli.report(engine="garden-skills", upstream=str(up) if up else None, tools=rows)
        for r in rows:
            print("%-24s %-9s %s" % (r["tool"], r["kind"], r["skill"] or "未安装"))


def main():
    ap = argparse.ArgumentParser(prog="adapter:garden-skills")
    ap.add_argument("command", choices=["check", "plan", "build", "preview", "render", "qc", "tools"])
    ap.add_argument("--workdir")
    ap.add_argument("--storyboard")
    args = ap.parse_args()
    ad = GardenAdapter()
    getattr(ad, args.command)(args)


if __name__ == "__main__":
    _cli.run(main)
