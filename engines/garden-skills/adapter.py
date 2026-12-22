"""garden-skills 工具集引擎（默认引擎）：上游仓库装齐全部 garden 技能，渲染走 motion-showreel。

  python engines/garden-skills/adapter.py check
  python engines/garden-skills/adapter.py tools    # 列出仓库里可用的工具与 SKILL.md 路径
  python engines/garden-skills/adapter.py plan  --workdir <wd>
  python engines/garden-skills/adapter.py build --workdir <wd>
  python engines/garden-skills/adapter.py preview --workdir <wd>
  python engines/garden-skills/adapter.py render --workdir <wd>

工程目录：<wd>/package/garden/（index.html + motion.js + timeline.js + assets/ + audio/）。
设计阶段按 motion-showreel 的 render(t) 契约写页面；build 缺工程时用上游 scaffold 初始化骨架。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base import Adapter, _cli  # noqa: E402
from core import project, registry  # noqa: E402
from _util import media_seconds, read_text  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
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


def _env():
    """把本包 ffmpeg 与常见 ffmpeg 安装目录塞进 PATH（motion-showreel 直接调 ffmpeg）。"""
    env = dict(os.environ)
    extra = [str(SKILL_ROOT)]
    for cand in (os.environ.get("KIVI_FFMPEG_BIN", ""),
                 "E:/project/OPC/ai_media_v1/.tools/ffmpeg-9.1-win64-shared/bin"):
        if cand and Path(cand).is_dir():
            extra.append(cand)
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    return env


class GardenAdapter(Adapter):
    def __init__(self):
        super().__init__("garden-skills")

    def _upstream(self):
        return registry.resolve_upstream(self.entry)

    def _scripts_dir(self):
        up = self._upstream()
        d = (up / "skills" / "motion-showreel" / "scripts") if up else None
        if not d or not (d / "render.mjs").is_file():
            _cli.fail(_cli.DEPS, "找不到 motion-showreel 上游：python scripts/engines.py install garden-skills")
        return d

    def _project_dir(self, wd):
        for cand in (wd / "package" / "garden", wd / "project" / "garden", wd / "garden"):
            if (cand / "index.html").is_file():
                return cand
        return wd / "package" / "garden"

    def _timeline_dur(self, pdir, default=6.0):
        text = read_text(pdir / "timeline.js")
        m = re.search(r"\bDUR\s*=\s*([\d.]+)", text)
        try:
            return float(m.group(1)) if m else default
        except ValueError:
            return default

    def tools(self, args):
        up = self._upstream()
        rows = []
        for name, (kind, desc) in TOOLS.items():
            skill = (up / "skills" / name / "SKILL.md") if up else None
            rows.append({"tool": name, "kind": kind, "desc": desc,
                         "skill": str(skill) if skill and skill.is_file() else None})
        _cli.report(engine="garden-skills", upstream=str(up) if up else None, tools=rows)
        for r in rows:
            print("%-24s %-9s %s" % (r["tool"], r["kind"], r["skill"] or "未安装"))

    def build(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        scripts = self._scripts_dir()
        pdir = self._project_dir(wd)
        if not (pdir / "index.html").is_file():
            sh = shutil.which("sh") or shutil.which("bash")
            if not sh:
                _cli.fail(_cli.DEPS, "缺 sh/bash，无法运行 motion-showreel scaffold.sh")
            pdir.parent.mkdir(parents=True, exist_ok=True)
            r = subprocess.run([sh, str(scripts / "scaffold.sh"), str(pdir), "--audio", "none"],
                               cwd=str(wd), capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0 or not (pdir / "index.html").is_file():
                _cli.fail(_cli.ERROR, "garden 工程初始化失败：%s" % ((r.stderr or r.stdout)[-300:]))
            print("garden 工程已用 motion-showreel 骨架初始化：%s" % pdir)
        html = read_text(pdir / "index.html")
        if "window.render" not in html and "render =" not in html:
            _cli.fail(_cli.NEED_USER,
                      "garden 工程缺 render(t) 契约（index.html 必须暴露 window.render(t)）："
                      "按 engines/garden-skills/upstream/skills/motion-showreel/SKILL.md 写画面")
        voice = next((p for p in (wd / "out" / "merged.wav", wd / "out" / "voice.wav") if p.is_file()), None)
        if voice:
            (pdir / "audio").mkdir(parents=True, exist_ok=True)
            dst = pdir / "audio" / "voice.wav"
            if voice.resolve() != dst.resolve():
                shutil.copyfile(voice, dst)
        dur = self._timeline_dur(pdir)
        _cli.report(engine="garden-skills", project_dir=str(pdir), duration_s=dur, voice=str(voice) if voice else "",
                    next="python engines/garden-skills/adapter.py preview --workdir %s" % wd)
        print("garden 工程就绪：%s（timeline %.1fs）" % (pdir, dur))

    def preview(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        scripts = self._scripts_dir()
        pdir = self._project_dir(wd)
        if not (pdir / "index.html").is_file():
            _cli.fail(_cli.ERROR, "缺少 garden 工程：%s（先运行 adapter.py build）" % pdir)
        node = shutil.which("node")
        if not node:
            _cli.fail(_cli.DEPS, "找不到 node（motion-showreel 渲染依赖 Node 18+）")
        dur = self._timeline_dur(pdir)
        times = sorted(set(round(min(max(dur * f, 0.2), max(dur - 0.1, 0.2)), 2) for f in (0.05, 0.3, 0.6, 0.9)))
        out = pdir / "qa" / "stills"
        r = subprocess.run([node, str(scripts / "render.mjs"), str(pdir), "--still",
                            ",".join(str(t) for t in times), "--sheet", "--out", str(out)],
                           cwd=str(pdir), env=_env(), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            _cli.report(engine="garden-skills", preview=False, detail=(r.stderr or r.stdout)[-300:],
                        next="按 motion-showreel SKILL.md 修正画面后重跑 preview")
            _cli.fail(_cli.ERROR, "garden 预览渲染失败：%s" % ((r.stderr or r.stdout)[-300:]))
        _cli.report(engine="garden-skills", project_dir=str(pdir), stills=str(out),
                    next="看 qa/stills 确认画面；确认后运行 adapter.py render --workdir %s" % wd)
        print("garden 预览帧已输出：%s" % out)

    def render(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        scripts = self._scripts_dir()
        pdir = self._project_dir(wd)
        if not (pdir / "index.html").is_file():
            _cli.fail(_cli.ERROR, "缺少 garden 工程：%s（先运行 adapter.py build）" % pdir)
        node = shutil.which("node")
        if not node:
            _cli.fail(_cli.DEPS, "找不到 node（motion-showreel 渲染依赖 Node 18+）")
        meta = project.load_meta(wd)
        size = "1080x1920" if meta.get("aspect") == "9:16" else "1920x1080"
        fps = "30"
        m = re.search(r"FPS=\$\{FPS:-(\d+)\}", read_text(pdir / "build.sh"))
        if m:
            fps = m.group(1)
        out = wd / "package" / "out" / "main.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [node, str(scripts / "render.mjs"), str(pdir), "--out", str(out), "--size", size, "--fps", fps]
        voice = pdir / "audio" / "voice.wav"
        if voice.is_file():
            cmd += ["--audio", str(voice)]
        r = subprocess.run(cmd, cwd=str(pdir), env=_env(), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0 or not out.is_file():
            _cli.fail(_cli.REMOTE_FAILED, "garden 渲染失败（exit %d）：%s" % (
                r.returncode, (r.stderr or r.stdout)[-300:]))
        _cli.report(engine="garden-skills", output=str(out), duration=media_seconds(str(out)),
                    next="python scripts/pipeline.py qc --workdir %s" % wd)
        print("成片已输出：%s" % out)

    def qc(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        dst = wd / "package" / "out" / "main.mp4"
        if not dst.is_file():
            _cli.fail(_cli.ERROR, "找不到成片：%s" % dst)
        _cli.report(engine="garden-skills", output=str(dst), duration=media_seconds(str(dst)),
                    next="按 references/packaging/guide.md 做抽帧审片与交付")
        print("成片时长：%s 秒" % media_seconds(str(dst)))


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
