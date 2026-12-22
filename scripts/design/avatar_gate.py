"""数字人口型同步门禁：数字人时长必须与配音时长对齐，禁止把短片段循环铺到不同口播上。

  python scripts/design/avatar_gate.py --workdir <wd> [--tolerance 0.5]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import media_seconds  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--tolerance", type=float, default=0.5)
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    avatar = wd / "avatar" / "final_avatar.mp4"
    voice = wd / "avatar" / "voice_final.wav"
    if not voice.is_file():
        voice = wd / "out" / "merged.wav"
    errors, warnings = [], []
    if not avatar.is_file():
        _cli.report(avatar=str(avatar), valid=True, skipped=True, note="没有数字人视频，跳过口型门禁")
        print("没有 avatar/final_avatar.mp4：跳过头部门禁")
        return
    if not voice.is_file():
        _cli.fail(_cli.NEED_USER, "缺配音文件：%s（先跑 voice 阶段）" % voice)
    av_d = media_seconds(str(avatar)) or 0.0
    vo_d = media_seconds(str(voice)) or 0.0
    if av_d <= 0 or vo_d <= 0:
        _cli.fail(_cli.ERROR, "读不到时长：avatar=%s voice=%s" % (av_d, vo_d))
    diff = abs(av_d - vo_d)
    if diff > a.tolerance:
        errors.append("数字人时长 %.2fs 与配音 %.2fs 不一致（差 %.2fs）；禁止把短数字人循环铺到不同口播上，"
                      "请重生成整条数字人，或只在匹配时间段展示并用静态口播图代替" % (av_d, vo_d, diff))
    report = {"avatar": str(avatar), "avatar_s": round(av_d, 2), "voice": str(voice),
              "voice_s": round(vo_d, 2), "diff_s": round(diff, 2), "tolerance_s": a.tolerance,
              "errors": errors, "warnings": warnings, "valid": not errors}
    _cli.report(**report)
    print("数字人口型门禁：avatar %.2fs / voice %.2fs（差 %.2fs）%s" % (
        av_d, vo_d, diff, "通过" if not errors else "未通过"))
    if errors:
        for e in errors:
            print("  [错误] " + e, file=sys.stderr)
        _cli.fail(_cli.ERROR, "数字人口型同步门禁未通过：%s" % errors[0])


if __name__ == "__main__":
    _cli.run(main)
