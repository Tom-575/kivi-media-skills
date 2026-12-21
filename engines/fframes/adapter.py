"""fframes 引擎适配器：build 脚手架工程，preview 抽帧，render 渲染并复制成片，qc 检查。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base import Adapter, run_adapter, _cli  # noqa: E402
from core import project, registry  # noqa: E402
from _util import media_seconds  # noqa: E402

TEMPLATE_DIR = Path(__file__).resolve().parent / "template"


class FramesAdapter(Adapter):
    def __init__(self):
        super().__init__("fframes")

    def _project_dir(self, args):
        if not getattr(args, "workdir", None):
            _cli.fail(_cli.USAGE, "需要 --workdir")
        wd = Path(args.workdir).expanduser().resolve()
        return wd, wd / "package" / "fframes"

    def build(self, args):
        wd, pdir = self._project_dir(args)
        ff = registry.resolve_upstream(self.entry)
        if not ff:
            _cli.fail(_cli.DEPS, "找不到 fframes 上游仓库：python scripts/engines.py install fframes（或设置 KIVI_ENGINE_FFRAMES）")
        meta = project.load_meta(wd)
        title = (meta.get("title") or "Kivi").replace('"', '\\"')
        width, height = (1080, 1920) if meta.get("aspect") == "9:16" else (1920, 1080)
        fps = 30
        crate, lib_name = "kivi-film", "kivi_film"

        (pdir / "src").mkdir(parents=True, exist_ok=True)
        (pdir / "media").mkdir(parents=True, exist_ok=True)
        (pdir / "data").mkdir(parents=True, exist_ok=True)
        for rel, dst in (("build.rs", "build.rs"), ("gitignore", ".gitignore")):
            src = TEMPLATE_DIR / rel
            if src.is_file() and not (pdir / dst).exists():
                shutil.copyfile(src, pdir / dst)
        font = TEMPLATE_DIR / "media" / "DMSans-Medium.ttf"
        if font.is_file() and not (pdir / "media" / font.name).exists():
            shutil.copyfile(font, pdir / "media" / font.name)

        repl = {
            "{{crate_name}}": crate,
            "{{lib_name}}": lib_name,
            "{{fframes_path}}": str(ff).replace("\\", "/"),
            "{{title}}": title,
            "{{width}}": str(width),
            "{{height}}": str(height),
            "{{fps}}": str(fps),
        }

        def fill(rel):
            text = (TEMPLATE_DIR / rel).read_text(encoding="utf-8")
            for k, v in repl.items():
                text = text.replace(k, v)
            return text

        for tmpl, out in (("Cargo.toml.tmpl", "Cargo.toml"), ("src/main.rs.tmpl", "src/main.rs"), ("src/lib.rs.tmpl", "src/lib.rs")):
            target = pdir / out
            if not target.exists():
                target.write_text(fill(tmpl), encoding="utf-8")
        # 动效原语 helper：与 src/lib.rs 同目录，直接 mod motion; 使用
        motion_src = TEMPLATE_DIR / "src" / "motion.rs"
        motion_dst = pdir / "src" / "motion.rs"
        if motion_src.is_file() and not motion_dst.exists():
            shutil.copyfile(motion_src, motion_dst)

        sb = wd / "design" / "storyboard.json"
        copied_media = []
        if sb.is_file():
            shutil.copyfile(sb, pdir / "data" / "storyboard.json")
            try:
                storyboard = json.loads(sb.read_text(encoding="utf-8"))
                for sc in storyboard.get("scenes") or []:
                    for m in sc.get("media") or []:
                        raw = m.get("path") if isinstance(m, dict) else None
                        if not raw:
                            continue
                        src_media = Path(raw) if Path(raw).is_absolute() else wd / raw
                        if src_media.is_file():
                            dst_media = pdir / "media" / src_media.name
                            if not dst_media.exists():
                                shutil.copyfile(src_media, dst_media)
                            if src_media.name not in copied_media:
                                copied_media.append(src_media.name)
            except Exception:
                pass

        copied = []
        brand_dir = project.resolve_brand(meta.get("brand"), wd) if meta.get("brand") else None
        if brand_dir:
            for name in ("presenter.png", "logo_on_light.png", "bgm.wav"):
                src = Path(brand_dir) / name
                if src.is_file():
                    dst = pdir / "media" / name
                    if not dst.exists():
                        shutil.copyfile(src, dst)
                    copied.append(name)
        for rel, name in (("avatar/voice_final.wav", "voice.wav"), ("avatar/final_avatar.mp4", "avatar.mp4"), ("out/merged.wav", "voice.wav")):
            src = wd / rel
            if src.is_file():
                dst = pdir / "media" / name
                if not dst.exists():
                    shutil.copyfile(src, dst)
                copied.append(name)

        _cli.report(engine="fframes", project_dir=str(pdir), media=copied + copied_media,
                    motion_helper=motion_dst.is_file(),
                    storyboard=(pdir / "data" / "storyboard.json").is_file(),
                    next="按 engines/fframes/SKILL.md 用 beats[].primitive 对应 src/motion.rs 写 package/fframes/src/lib.rs 场景；然后 cargo run --release -- inspect / frame / render")
        print("fframes 工程已就绪：%s" % pdir)

    def _cargo(self, pdir, extra):
        exe = shutil.which("cargo")
        if not exe:
            _cli.fail(_cli.DEPS, "找不到 cargo：安装 Rust 工具链（rustup）")
        r = subprocess.run([exe, "run", "--release", "--", *extra], cwd=str(pdir))
        if r.returncode != 0:
            _cli.fail(_cli.REMOTE_FAILED, "fframes 命令失败（exit %d）：%s" % (r.returncode, " ".join(extra)))

    def preview(self, args):
        wd, pdir = self._project_dir(args)
        if not (pdir / "Cargo.toml").is_file():
            _cli.fail(_cli.ERROR, "还没有 fframes 工程：先运行 adapter.py build --workdir <wd>")
        self._cargo(pdir, ["frame", "1s,50%,end"])
        frames = sorted(p.name for p in (pdir / "frames").glob("*")) if (pdir / "frames").is_dir() else []
        _cli.report(engine="fframes", frames=frames,
                    next="看图确认风格；确认后运行 adapter.py render --workdir <wd>")
        print("抽帧完成：%s" % (pdir / "frames"))

    def render(self, args):
        wd, pdir = self._project_dir(args)
        if not (pdir / "Cargo.toml").is_file():
            _cli.fail(_cli.ERROR, "还没有 fframes 工程：先运行 adapter.py build --workdir <wd>")
        self._cargo(pdir, ["render"])
        out = pdir / "out.mp4"
        if not out.is_file():
            _cli.fail(_cli.ERROR, "渲染完成但找不到 %s" % out)
        dst = wd / "package" / "out" / "main.mp4"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out, dst)
        _cli.report(engine="fframes", output=str(dst), duration=media_seconds(str(dst)),
                    next="python scripts/pipeline.py qc --workdir %s" % wd)
        print("成片已复制：%s" % dst)

    def qc(self, args):
        wd, _ = self._project_dir(args)
        dst = wd / "package" / "out" / "main.mp4"
        if not dst.is_file():
            _cli.fail(_cli.ERROR, "找不到成片：%s" % dst)
        secs = media_seconds(str(dst))
        _cli.report(engine="fframes", output=str(dst), duration=secs,
                    next="按 references/packaging/guide.md 做抽帧审片与交付")
        print("成片时长：%s 秒" % secs)


if __name__ == "__main__":
    run_adapter(FramesAdapter())
