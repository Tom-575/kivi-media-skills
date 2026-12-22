"""popost 引擎适配器：直接渲染 HTML/CSS 场景工程（project/video.json + project/scenes/*.html）。

适合贴纸信息图、便签排版、多图层文字动画等 HTML/CSS 友好的复刻风格。
工程由 kivi-design 按 repos/popost/skills/popost/SKILL.md 产出，适配器只做校验/渲染/成片复制。
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base import Adapter, run_adapter, _cli  # noqa: E402
from core import project, registry  # noqa: E402
from _util import media_seconds  # noqa: E402


class PopostAdapter(Adapter):
    def __init__(self):
        super().__init__("popost")

    def _dirs(self, args):
        if not getattr(args, "workdir", None):
            _cli.fail(_cli.USAGE, "需要 --workdir")
        wd = Path(args.workdir).expanduser().resolve()
        for cand in (wd / "project", wd / "popost", wd / "package" / "popost"):
            if (cand / "video.json").is_file():
                return wd, cand
        return wd, wd / "project"

    def _require_project(self, wd, pdir):
        if not (pdir / "video.json").is_file():
            _cli.fail(_cli.NEED_USER,
                      "没有 popost 工程（缺 %s）：design 阶段需按 repos/popost/skills/popost/SKILL.md "
                      "产出 video.json + scenes/*.html + assets/，而不是只写 fframes 的 lib.rs" % (pdir / "video.json"))
        if not list((pdir / "scenes").glob("*.html")):
            _cli.fail(_cli.NEED_USER, "popost 工程缺 scenes/*.html：%s" % (pdir / "scenes"))

    def build(self, args):
        wd, pdir = self._dirs(args)
        self._require_project(wd, pdir)
        meta = project.load_meta(wd)
        scenes = sorted(p.name for p in (pdir / "scenes").glob("*.html"))
        _cli.report(engine="popost", project_dir=str(pdir), scenes=scenes,
                    title=meta.get("title") or "", next="运行 adapter.py preview 抽帧或 adapter.py render 渲染")
        print("popost 工程就绪：%s（%d 个场景）" % (pdir, len(scenes)))

    def preview(self, args):
        wd, pdir = self._dirs(args)
        self._require_project(wd, pdir)
        # popost 自带审片命令：video look 生成关键帧/预览（若版本不支持则退回 render 抽帧）
        popost = registry.find_bin("popost")
        if not popost:
            _cli.fail(_cli.DEPS, "找不到 popost CLI：npm i -g popost（或把 popost 加入 PATH）")
        r = subprocess.run([popost, "video", "look", str(pdir)], cwd=str(pdir), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            _cli.report(engine="popost", preview="look 不可用", detail=(r.stderr or r.stdout)[-300:],
                        next="可直接运行 adapter.py render --workdir %s" % wd)
            print("popost look 不可用，跳过抽帧预览；请直接渲染后看片")
            return
        _cli.report(engine="popost", project_dir=str(pdir), next="看预览帧确认；确认后运行 adapter.py render --workdir %s" % wd)
        print("popost 预览完成：%s" % pdir)

    def render(self, args):
        wd, pdir = self._dirs(args)
        self._require_project(wd, pdir)
        popost = registry.find_bin("popost")
        if not popost:
            _cli.fail(_cli.DEPS, "找不到 popost CLI：npm i -g popost（或把 popost 加入 PATH）")
        out = wd / "package" / "out" / "main.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([popost, "video", "render", str(pdir), "--out", str(out)], cwd=str(pdir),
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not out.is_file():
            _cli.fail(_cli.REMOTE_FAILED, "popost render 失败（exit %d）：%s" % (
                r.returncode, (r.stderr or r.stdout)[-300:]))
        _cli.report(engine="popost", output=str(out), duration=media_seconds(str(out)),
                    next="python scripts/pipeline.py qc --workdir %s" % wd)
        print("成片已输出：%s" % out)

    def qc(self, args):
        wd, _ = self._dirs(args)
        dst = wd / "package" / "out" / "main.mp4"
        if not dst.is_file():
            _cli.fail(_cli.ERROR, "找不到成片：%s" % dst)
        _cli.report(engine="popost", output=str(dst), duration=media_seconds(str(dst)),
                    next="按 references/packaging/guide.md 做抽帧审片与交付")
        print("成片时长：%s 秒" % media_seconds(str(dst)))


if __name__ == "__main__":
    run_adapter(PopostAdapter())
