"""单入口阶段编排器：把一条视频按阶段推进，每阶段落盘、可单独重跑。

  python scripts/pipeline.py init   --title "标题" --copy copy.txt --brand kivi
  python scripts/pipeline.py script --workdir <wd> [--approve "用户确认原话"]
  python scripts/pipeline.py brand  --workdir <wd> [--brand <名字/路径>]
  python scripts/pipeline.py voice  --workdir <wd> [--yes]
  python scripts/pipeline.py avatar --workdir <wd> [--avatar none] [--yes]
  python scripts/pipeline.py design --workdir <wd>
  python scripts/pipeline.py pack   --workdir <wd> [--engine <id>] [--action plan|build|preview|render]
  python scripts/pipeline.py qc     --workdir <wd>
  python scripts/pipeline.py all    --workdir <wd>
  python scripts/pipeline.py mode   --workdir <wd> --mode auto|manual

阶段脚本失败时退出码非零，机读结果（--json）里有 error 与 next。
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cli  # noqa: E402
from _util import media_seconds  # noqa: E402
from core import project, registry, run_manifest  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[1]
STAGES = ["script", "brand", "voice", "avatar", "design", "pack", "qc"]


def run_script(rel_path, args):
    """运行本包内的脚本（相对 SKILL_ROOT），原样打印输出并返回 (退出码, 最后一行 JSON)。"""
    script = SKILL_ROOT / rel_path
    if not script.is_file():
        _cli.fail(_cli.DEPS, "找不到脚本：%s" % script)
    cmd = [sys.executable, str(script), *args, "--json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = r.stdout.rstrip("\n").split("\n")
    res = {}
    if lines and lines[-1].startswith("{"):
        try:
            res = json.loads(lines[-1])
            lines = lines[:-1]
        except ValueError:
            pass
    if "\n".join(lines).strip():
        print("\n".join(lines), flush=True)
    if r.stderr.strip():
        print(r.stderr.rstrip(), file=sys.stderr, flush=True)
    return r.returncode, res


def resolve_wd(args):
    wd = args.workdir or project.latest_workdir()
    if not wd:
        _cli.fail(_cli.USAGE, "需要 --workdir（还没有项目：先运行 python scripts/pipeline.py init）")
    wd = Path(wd).expanduser().resolve()
    if not wd.is_dir():
        _cli.fail(_cli.USAGE, "项目目录不存在：%s" % wd)
    return wd


def stage_init(args):
    wd, meta = project.init_workdir(
        title=args.title or "", copy=args.copy, brand=args.brand, engine=args.engine,
        aspect=args.aspect, duration=args.duration, workdir=args.workdir, avatar=args.avatar)
    if args.mode:
        meta["mode"] = args.mode
        project.save_meta(wd, meta)
    _cli.report(workdir=str(wd), meta=meta,
                next="python scripts/pipeline.py script --workdir %s" % wd)
    print("项目已建立：%s" % wd)


def stage_script(args):
    wd = resolve_wd(args)
    if args.copy:
        src = Path(args.copy).expanduser()
        if not src.is_file():
            _cli.fail(_cli.USAGE, "找不到文案文件：%s" % src)
        dst = wd / "copy.txt"
        if src.resolve() != dst.resolve():
            shutil.copyfile(src, dst)
    if not (wd / "copy.txt").is_file():
        _cli.fail(_cli.NEED_USER, "缺少 copy.txt：先按 skills/kivi-script 写稿")
    meta = project.load_meta(wd)
    target = meta.get("duration_target") or 0
    copy_args = ["--workdir", str(wd)]
    if target:
        copy_args += ["--target-seconds", str(target)]
    code, res = run_script("scripts/script/check_copy.py", copy_args)
    if code != 0:
        _cli.report(check=res, next=res.get("next"))
        _cli.fail(code, res.get("error") or "文案体检未通过")
    if not args.approve:
        _cli.report(chars=res.get("chars"), est_seconds=res.get("est_seconds"), gate="copy",
                    next="把文案与预计时长交给用户审稿；通过后运行：python scripts/pipeline.py script --workdir %s --approve \"用户原话\"" % wd)
        _cli.fail(_cli.NEED_USER, "等待用户审稿确认（文案 %s 字，约 %s 秒）" % (res.get("chars"), res.get("est_seconds")))
    project.lock_copy(wd, args.approve)
    project.ensure_script_json(wd)
    project.record_stage(wd, "script", outputs=["copy.txt", "script.json", "copy.sha256"],
                         input_hash=project.copy_sha(wd))
    _cli.report(copy_locked=True, copy_sha256=project.copy_sha(wd),
                next="python scripts/pipeline.py brand --workdir %s" % wd)
    print("文案已锁定（%s）：%s" % (project.copy_sha(wd), wd))


def stage_brand(args):
    wd = resolve_wd(args)
    meta = project.load_meta(wd)
    if args.brand:
        bd = project.resolve_brand(args.brand, wd)
        if not bd or not Path(bd).is_dir():
            _cli.fail(_cli.NEED_USER, "品牌包不存在：%s。按 skills/kivi-brand 初始化：python scripts/brand/check_brand.py --init --brand %s --name \"<系列名>\"" % (args.brand, args.brand))
        meta["brand"] = args.brand
        project.save_meta(wd, meta)
    ref = meta.get("brand") or project.default_brand()
    if not ref:
        _cli.fail(_cli.NEED_USER, "项目还没有品牌包：按 skills/kivi-brand 建包，然后 python scripts/pipeline.py brand --workdir %s --brand <名字/路径>" % wd)
    if meta.get("brand") != ref:
        meta["brand"] = ref
        project.save_meta(wd, meta)
    bd = project.resolve_brand(ref, wd)
    if not bd or not Path(bd).is_dir():
        _cli.fail(_cli.NEED_USER, "品牌包不存在：%s（先按 skills/kivi-brand 初始化）" % bd)
    code, res = run_script("scripts/brand/check_brand.py", ["--brand", str(bd)])
    if code != 0:
        _cli.report(brand=res, next=res.get("next"))
        _cli.fail(code, res.get("error") or "品牌包校验未通过")
    project.record_stage(wd, "brand", outputs=[str(bd)])
    _cli.report(brand_dir=str(bd), brand_hash=res.get("hash"), frozen=res.get("frozen"),
                next="python scripts/pipeline.py voice --workdir %s" % wd)
    print("品牌包就绪：%s" % bd)


def _delegate(stage, wd, args, guide):
    runner = SKILL_ROOT / "scripts" / stage / "run.py"
    if not runner.is_file():
        _cli.fail(_cli.DEPS, "%s 阶段后端尚未接入：按 %s 实现 scripts/%s/run.py" % (stage, guide, stage))
    cmd = [sys.executable, str(runner), "--workdir", str(wd)] + (["--yes"] if args.yes else [])
    r = subprocess.run(cmd)
    if r.returncode != 0:
        raise SystemExit(r.returncode)
    project.record_stage(wd, stage)


def stage_voice(args):
    wd = resolve_wd(args)
    if not project.copy_locked(wd):
        _cli.fail(_cli.NEED_USER, "文案尚未锁定：先完成 script 审稿（pipeline.py script --workdir %s --approve \"用户原话\"）" % wd)
    _delegate("voice", wd, args, "references/voice/guide.md")
    meta = project.load_meta(wd)
    target = meta.get("duration_target") or 0
    audio = next((p for p in (wd / "out" / "merged.wav", wd / "out" / "voice.wav") if p.is_file()), None)
    if audio is None:
        cands = sorted((wd / "out").glob("*.wav"))
        audio = cands[0] if cands else None
    if audio:
        a_args = ["--audio", str(audio)]
        if target:
            a_args += ["--target-seconds", str(target)]
        code, ares = run_script("scripts/design/audio_gate.py", a_args)
        (wd / "qc").mkdir(exist_ok=True)
        (wd / "qc" / "audio_voice_report.json").write_text(json.dumps(ares, ensure_ascii=False, indent=1), encoding="utf-8")
        if code != 0:
            _cli.report(audio=ares, next="按音频门禁压缩文案或重配音后重跑 voice")
            _cli.fail(code, ares.get("error") or "音频门禁未通过")
    _cli.report(next="python scripts/pipeline.py avatar --workdir %s" % wd)


def stage_avatar(args):
    wd = resolve_wd(args)
    meta = project.load_meta(wd)
    if args.avatar == "none":
        meta["avatar"] = "none"
        project.save_meta(wd, meta)
    engine_id = meta.get("engine") or registry.default_engine()
    entry = registry.get_engine(engine_id)
    if meta.get("avatar") == "none" or (entry and not entry.get("needs_avatar")):
        project.record_stage(wd, "avatar", status="skipped", note="引擎或配置不需要人物层")
        _cli.report(skipped=True, next="python scripts/pipeline.py design --workdir %s" % wd)
        print("跳过数字人阶段")
        return
    _delegate("avatar", wd, args, "references/avatar/guide.md")
    _cli.report(next="python scripts/pipeline.py design --workdir %s" % wd)


def _design_gen(wd):
    state = project.load_state(wd)
    return ((state.get("stages") or {}).get("design") or {}).get("design_gen") or ""


def _design_stale(wd):
    gen = _design_gen(wd)
    sbp = wd / "design" / "storyboard.json"
    if gen and Path(gen).is_file() and sbp.is_file():
        return Path(gen).stat().st_mtime > sbp.stat().st_mtime
    return False


def _material_gate(wd):
    """模板 asset_manifest 要求 collected_* 时，设计前必须有已归档的真实素材。"""
    st_path = wd / "design" / "style-template.json"
    if not st_path.is_file():
        return
    try:
        st = json.loads(st_path.read_text(encoding="utf-8"))
    except Exception:
        return
    required = [x for x in (st.get("asset_manifest") or [])
                if isinstance(x, dict) and str(x.get("kind") or "").startswith("collected_")
                and x.get("required") is True]
    if not required:
        return
    res = wd / "assets" / "research"
    manifests = sorted(res.glob("*/manifest.json")) if res.is_dir() else []
    img_exts = (".jpg", ".jpeg", ".png", ".webp")
    vid_exts = (".mp4", ".webm", ".mov", ".m4v")
    files = [p for p in res.rglob("*") if p.is_file()] if res.is_dir() else []
    gaps = []
    for item in required:
        kind = item.get("kind")
        pool = [p for p in files if p.suffix.lower() in (vid_exts if kind == "collected_video" else img_exts)]
        if not pool:
            gaps.append("%s(%s)" % (item.get("id") or kind, kind))
    if not manifests or gaps:
        tid = st.get("template_id") or st.get("id") or "<template-id>"
        _cli.fail(_cli.NEED_USER,
                  "模板要求真实素材但缺少归档：%s；先运行 python scripts/material/material.py collect <来源/关键词> --workdir %s --style %s --out assets/research（采集失败按 kivi-material 换源/截图补齐）" % (
                      "、".join(gaps) or "assets/research/*/manifest.json", wd, tid))


def stage_design(args):
    wd = resolve_wd(args)
    gen = ""
    if getattr(args, "generate", None):
        gp = Path(args.generate).expanduser()
        if not gp.is_absolute():
            gp = (Path.cwd() / gp).resolve()
        if not gp.is_file():
            _cli.fail(_cli.USAGE, "找不到设计生成器：%s" % gp)
        r = subprocess.run([sys.executable, str(gp)], cwd=str(SKILL_ROOT))
        if r.returncode != 0:
            _cli.fail(_cli.ERROR, "设计生成器执行失败：%s" % gp)
        gen = str(gp)
    elif _design_stale(wd):
        _cli.fail(_cli.NEED_USER, "设计脚本比 storyboard 新，先重跑：python scripts/pipeline.py design --workdir %s --generate %s" % (wd, _design_gen(wd)))
    if not (wd / "design" / "storyboard.json").is_file():
        _cli.fail(_cli.NEED_USER, "缺少 design/storyboard.json：按 skills/kivi-design/SKILL.md 写分镜与 STYLE.md")
    if not getattr(args, "skip_material", False):
        _material_gate(wd)
    meta = project.load_meta(wd)
    st_path = wd / "design" / "style-template.json"
    engine_id = meta.get("engine") or ""
    if not engine_id and st_path.is_file():
        try:
            engine_id = (json.loads(st_path.read_text(encoding="utf-8")).get("engine_hint") or "").strip()
        except Exception:
            engine_id = ""
    sb_args = ["--workdir", str(wd)]
    if engine_id:
        sb_args += ["--engine", engine_id]
    code, res = run_script("scripts/design/validate_storyboard.py", sb_args)
    if code != 0:
        _cli.report(validation=res, next=res.get("next"))
        _cli.fail(code, res.get("error") or "分镜校验未通过")
    code, pcov = run_script("scripts/design/presenter_coverage.py", ["--workdir", str(wd)])
    if code != 0:
        _cli.report(presenter_coverage=pcov, next="按场景补齐品牌数字人片段（每句口播一段），禁止 LIVE 小窗静图兜底")
        _cli.fail(code, pcov.get("error") or "画中画真人口播覆盖校验未通过")
    if engine_id == "popost" or (wd / "project" / "video.json").is_file() or (wd / "popost" / "video.json").is_file():
        code, pres = run_script("scripts/design/validate_popost.py", ["--workdir", str(wd)])
        if code != 0:
            _cli.report(popost_validation=pres, next="按 skills/kivi-design/SKILL.md 与 references/engines/popost.md 补齐 project/video.json 与 scenes/*.html")
            _cli.fail(code, pres.get("error") or "popost 工程校验未通过")
    code, sres = run_script("scripts/design/validate_style.py", ["--workdir", str(wd)])
    if code != 0:
        _cli.report(style_validation=sres, next="按 skills/kivi-design/SKILL.md 补齐 design/STYLE.md 五节")
        _cli.fail(code, sres.get("error") or "STYLE.md 校验未通过")
    if (wd / "design" / "style-template.json").is_file():
        code, sres = run_script("scripts/style/style.py", ["verify", "--workdir", str(wd)])
        if code != 0:
            _cli.report(style_template=sres, next="按 skills/kivi-video-style-reuse/SKILL.md 补齐品牌注入与 STYLE.md")
            _cli.fail(code, sres.get("error") or "风格模板品牌套用检查未通过")
    # 封面校验：模板要求封面或已有 cover.json 时必须通过
    cover_required = False
    if (wd / "design" / "style-template.json").is_file():
        try:
            st = json.loads((wd / "design" / "style-template.json").read_text(encoding="utf-8"))
            cover_required = bool((st.get("cover") or {}).get("required"))
        except Exception:
            pass
    if (wd / "design" / "cover.json").is_file() or cover_required:
        code, cres = run_script("scripts/design/validate_cover.py", ["--workdir", str(wd)])
        if code != 0:
            _cli.report(cover_validation=cres, next="按 skills/kivi-cover-reuse/SKILL.md 补 design/cover.json")
            _cli.fail(code, cres.get("error") or "封面校验未通过")
    outputs = ["design/storyboard.json", "design/STYLE.md"]
    if (wd / "design" / "style-template.json").is_file():
        outputs.append("design/style-template.json")
    if (wd / "design" / "cover.json").is_file():
        outputs.append("design/cover.json")
    if (wd / "project" / "video.json").is_file():
        outputs.append("project/video.json")
    project.record_stage(wd, "design", outputs=outputs,
                         input_hash=project.copy_sha(wd))
    if gen:
        state = project.load_state(wd)
        state.setdefault("stages", {}).setdefault("design", {})["design_gen"] = gen
        project.save_state(wd, state)
    _cli.report(valid=True, scenes=res.get("scenes"),
                next="出 3 张风格静帧 + 5 秒样段并停下等用户确认；通过后运行 python scripts/pipeline.py pack --workdir %s" % wd)
    print("分镜校验通过：%s 个场景" % res.get("scenes"))


def _ensure_assets(wd):
    """模板有 asset_manifest 且尚未产出素材时，自动生成（本地生图不可用会程序化兜底）。"""
    st_path = wd / "design" / "style-template.json"
    if not st_path.is_file():
        return
    try:
        st = json.loads(st_path.read_text(encoding="utf-8"))
    except Exception:
        return
    if not st.get("asset_manifest"):
        return
    if (wd / "assets" / "generated" / "manifest.json").is_file():
        return
    script = SKILL_ROOT / "scripts" / "material" / "gen_assets.py"
    if not script.is_file():
        return
    r = subprocess.run([sys.executable, str(script), "--workdir", str(wd), "--use-model"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        _cli.report(assets={"error": (r.stderr or r.stdout or "").strip()[-300:]},
                    next="按 skills/kivi-material 补素材后重跑 pack")
        _cli.fail(_cli.ERROR, "模板素材清单生成失败")
    print((r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else "素材已生成")


def _prepare_engine_project(wd, engine_id):
    """pack 前：按需生成模板素材、缺 garden 工程时编译 storyboard、对引擎目录做变量注入。"""
    _ensure_assets(wd)
    if engine_id == "garden-skills" and not (wd / "package" / "garden" / "index.html").is_file() \
            and (wd / "design" / "storyboard.json").is_file():
        code, res = run_script("scripts/design/compile_garden.py", ["--workdir", str(wd)])
        if code != 0:
            _cli.report(compile=res, next=res.get("next"))
            _cli.fail(code, res.get("error") or "garden 工程编译失败")
    for sub in ("package", "project"):
        if (wd / sub).is_dir():
            code, res = run_script("scripts/design/inject_vars.py", ["--workdir", str(wd), "--dir", sub])
            if code != 0:
                _cli.report(inject=res, next=res.get("next"))
                _cli.fail(code, res.get("error") or "变量注入失败：补齐品牌/文案/素材上下文")


def stage_pack(args):
    wd = resolve_wd(args)
    if not getattr(args, "skip_material", False):
        _material_gate(wd)
    meta = project.load_meta(wd)
    if _design_stale(wd):
        _cli.fail(_cli.NEED_USER, "设计脚本比 storyboard 新，先重跑：python scripts/pipeline.py design --workdir %s --generate %s" % (wd, _design_gen(wd)))
    ref = meta.get("brand") or project.default_brand()
    if ref:
        bd = project.resolve_brand(ref, wd)
        if bd and Path(bd).is_dir():
            code, bres = run_script("scripts/brand/check_brand.py", ["--brand", str(bd)])
            if code != 0:
                _cli.report(brand_preflight=bres, next="按 skills/kivi-brand 补齐品牌资产后重跑")
                _cli.fail(code, bres.get("error") or "品牌包预检未通过")
    if (wd / "design" / "cover.json").is_file():
        code, cres = run_script("scripts/design/validate_cover.py", ["--workdir", str(wd)])
        if code != 0:
            _cli.report(cover_validation=cres, next="按 skills/kivi-cover-reuse 修正封面后重跑")
            _cli.fail(code, cres.get("error") or "封面校验未通过")
    engine_id = args.engine or meta.get("engine")
    if not engine_id and (wd / "design" / "style-template.json").is_file():
        try:
            engine_id = (json.loads((wd / "design" / "style-template.json").read_text(encoding="utf-8"))
                         .get("engine_hint") or "").strip() or None
        except Exception:
            engine_id = None
    if not engine_id and (wd / "project" / "video.json").is_file():
        engine_id = "popost"
    engine_id = engine_id or registry.default_engine()
    entry = registry.get_engine(engine_id)
    if not entry:
        _cli.fail(_cli.USAGE, "未知引擎：%s（python scripts/engines.py list）" % engine_id)
    if args.engine and meta.get("engine") != engine_id:
        meta["engine"] = engine_id
        project.save_meta(wd, meta)
    info = registry.check_engine(entry)
    if not info["ok"]:
        _cli.report(engine=info, next="python scripts/engines.py check %s" % engine_id)
        _cli.fail(_cli.DEPS, "引擎 %s 不可用：上游=%s，缺依赖=%s" % (engine_id, info["upstream"], info["missing_bins"]))
    action = args.action or "plan"
    _prepare_engine_project(wd, engine_id)
    code, res = run_script(entry["adapter"], [action, "--workdir", str(wd)])
    if code != 0:
        _cli.report(engine=engine_id, action=action, adapter=res, next=res.get("next"))
        _cli.fail(code, res.get("error") or "引擎 %s 的 %s 失败" % (engine_id, action))
    if action == "render":
        project.record_stage(wd, "pack", outputs=["package/out/main.mp4"])
    nxt = ("python scripts/pipeline.py qc --workdir %s" % wd) if action == "render" else (
        "python scripts/pipeline.py pack --workdir %s --engine %s --action build" % (wd, engine_id))
    _cli.report(engine=engine_id, action=action, next=nxt)


def stage_qc(args):
    wd = resolve_wd(args)
    main_mp4 = wd / "package" / "out" / "main.mp4"
    if not main_mp4.is_file():
        _cli.fail(_cli.ERROR, "找不到成片：%s（先完成 pack 阶段渲染）" % main_mp4)
    final_dir = wd / "final"
    final_dir.mkdir(exist_ok=True)
    finals = sorted(final_dir.glob("*.mp4"))
    if not finals:
        dst = final_dir / ("%s-1080p.mp4" % wd.name)
        shutil.copyfile(main_mp4, dst)
        finals = [dst]
    (wd / "qc").mkdir(exist_ok=True)
    code, motion = run_script("scripts/design/motion_gate.py", ["--video", str(finals[0])])
    (wd / "qc" / "motion_report.json").write_text(json.dumps(motion, ensure_ascii=False, indent=1), encoding="utf-8")
    if code != 0:
        _cli.report(motion=motion, next=motion.get("next"))
        _cli.fail(code, motion.get("error") or "运动门禁未通过：成片动画不足")
    meta = project.load_meta(wd)
    target = meta.get("duration_target") or 0
    a_args = ["--video", str(finals[0])]
    if target:
        a_args += ["--target-seconds", str(target)]
    code, audio = run_script("scripts/design/audio_gate.py", a_args)
    (wd / "qc" / "audio_report.json").write_text(json.dumps(audio, ensure_ascii=False, indent=1), encoding="utf-8")
    if code != 0:
        _cli.report(audio=audio, next=audio.get("next"))
        _cli.fail(code, audio.get("error") or "音频门禁未通过")
    if (wd / "avatar" / "final_avatar.mp4").is_file():
        code, avatar_report = run_script("scripts/design/avatar_gate.py", ["--workdir", str(wd)])
        (wd / "qc" / "avatar_report.json").write_text(json.dumps(avatar_report, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
        if code != 0:
            _cli.report(avatar=avatar_report, next="重生成与配音等长的数字人，或只在匹配时间段展示数字人")
            _cli.fail(code, avatar_report.get("error") or "数字人口型同步门禁未通过")
    # 保真门禁：有参考片时把成片与参考片测量对比（popost/ffmpeg 本地，0 credits）
    code, fid = run_script("scripts/design/fidelity_gate.py", ["--workdir", str(wd), "--video", str(finals[0])])
    (wd / "qc" / "fidelity_report.json").write_text(json.dumps(fid, ensure_ascii=False, indent=1), encoding="utf-8")
    if code != 0:
        _cli.report(fidelity=fid, next=fid.get("next"))
        _cli.fail(code, fid.get("error") or "保真门禁未通过：成片与参考片风格差距过大")
    manifest = run_manifest.write_manifest(wd)
    project.record_stage(wd, "qc", outputs=[str(p.relative_to(wd)) for p in finals] + ["run_manifest.json"])
    _cli.report(final_files=[str(p) for p in finals], duration=media_seconds(str(finals[0])),
                motion=motion, audio=audio, manifest=str(wd / "run_manifest.json"),
                next="按 references/pipeline.md 交付汇报；可运行 python scripts/cleanup.py --workdir %s --yes 清理" % wd)
    print("成片已就位：%s" % finals[0])


def stage_mode(args):
    wd = resolve_wd(args)
    if args.mode not in ("auto", "manual"):
        _cli.fail(_cli.USAGE, "--mode 只能是 auto 或 manual")
    meta = project.load_meta(wd)
    meta["mode"] = args.mode
    project.save_meta(wd, meta)
    _cli.report(workdir=str(wd), mode=args.mode,
                next="auto=Bot 自行决策只在必停闸门停；manual=先一次问齐 6 项再动手")


def stage_batch(args):
    """批量：按 manifest（JSON 数组）对多个已备好分镜的项目依次 pack/render + qc。"""
    mp = Path(args.manifest).expanduser()
    if not mp.is_file():
        _cli.fail(_cli.USAGE, "找不到 batch manifest：%s" % mp)
    jobs = json.loads(mp.read_text(encoding="utf-8"))
    if not isinstance(jobs, list) or not jobs:
        _cli.fail(_cli.USAGE, "batch manifest 必须是非空数组：[{workdir, stages?, engine?, action?}]")
    results, failed = [], 0
    for i, job in enumerate(jobs):
        if not isinstance(job, dict) or not job.get("workdir"):
            results.append({"index": i, "ok": False, "error": "缺 workdir"})
            failed += 1
            continue
        wd = Path(job["workdir"]).expanduser().resolve()
        stages = job.get("stages") or ["pack", "qc"]
        item = {"index": i, "workdir": str(wd), "stages": {}, "ok": True}
        for st in stages:
            sub = argparse.Namespace(workdir=str(wd), engine=job.get("engine"),
                                     action=job.get("action") or "render", yes=True,
                                     generate=None, avatar=None, brand=None, copy=None,
                                     title=None, aspect=None, duration=None, mode=None)
            try:
                if st == "pack":
                    stage_pack(sub)
                elif st == "qc":
                    stage_qc(sub)
                elif st == "design":
                    stage_design(sub)
                else:
                    _cli.fail(_cli.USAGE, "batch 不支持的阶段：%s" % st)
                item["stages"][st] = "done"
            except SystemExit as exc:
                item["stages"][st] = "failed"
                item["ok"] = False
                item["error"] = "stage %s exit %s" % (st, exc.code)
                break
        if not item["ok"]:
            failed += 1
        results.append(item)
    _cli.report(total=len(jobs), failed=failed, results=results,
                next="查看 qc/fidelity_report.json 与 run_manifest.json；失败项按 error 重跑")
    if failed:
        _cli.fail(_cli.ERROR, "batch 有 %d/%d 个项目失败" % (failed, len(jobs)))
    print("批量完成：%d 个项目全部成功" % len(jobs))


HANDLERS = {
    "script": stage_script,
    "brand": stage_brand,
    "voice": stage_voice,
    "avatar": stage_avatar,
    "design": stage_design,
    "pack": stage_pack,
    "qc": stage_qc,
    "mode": stage_mode,
    "batch": stage_batch,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["init"] + STAGES + ["all", "mode", "batch"])
    ap.add_argument("--workdir")
    ap.add_argument("--title", default="")
    ap.add_argument("--copy")
    ap.add_argument("--brand")
    ap.add_argument("--engine")
    ap.add_argument("--aspect", default="16:9")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--approve")
    ap.add_argument("--avatar")
    ap.add_argument("--mode", choices=["auto", "manual"])
    ap.add_argument("--action", choices=["plan", "build", "preview", "render", "qc"], default="plan")
    ap.add_argument("--generate", help="设计生成器脚本路径（design 阶段先执行再校验）")
    ap.add_argument("--skip-material", action="store_true", help="跳过真实素材门禁（仅调试用；模板要求 collected_* 时需显式确认）")
    ap.add_argument("--manifest", help="batch 清单 JSON：[{workdir, stages?, engine?, action?}]")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    if a.stage == "init":
        stage_init(a)
        return
    if a.stage == "all":
        wd = resolve_wd(a)
        a.workdir = str(wd)
        for name in STAGES:
            st = project.stage_status(wd)["stages"][name]["status"]
            if st in ("done", "skipped"):
                continue
            print("\n==== 阶段：%s" % name)
            HANDLERS[name](a)
        _cli.report(workdir=str(wd), done=True, next="全部阶段完成；按 references/pipeline.md 交付")
        return
    HANDLERS[a.stage](a)


if __name__ == "__main__":
    _cli.run(main)
