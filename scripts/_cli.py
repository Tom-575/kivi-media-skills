"""kivi-media 脚本共用的命令行约定：退出码、--json 机读结果、UTF-8 输出。

脚本里：
    import _cli
    _cli.report(stage="script", next="...")
    _cli.fail(_cli.NEED_USER, "需要用户确认文案")
    if __name__ == "__main__":
        _cli.run(main)

调用方加 --json：脚本照常打印给人看的中文，最后一行额外输出一行 JSON：
    {"script": "pipeline.py", "ok": true, "exit": 0, "exit_name": "ok", "error": null, ...report}

退出码（全技能统一）：
    0 ok              成功
    1 error           一般错误、校验没通过、缺前一步产物
    2 usage           参数写错、文件不存在
    3 no_key          本机没有密钥
    4 key_rejected    密钥被拒绝
    5 need_user       需要用户提供东西或做决定
    6 file_locked     输出文件被占用
    7 deps            依赖没装上
    8 remote_failed   云端任务或接口调用失败
"""
import json
import os
import sys
import traceback

OK, ERROR, USAGE, NO_KEY, KEY_REJECTED, NEED_USER, FILE_LOCKED, DEPS, REMOTE_FAILED = range(9)
NAMES = {
    OK: "ok", ERROR: "error", USAGE: "usage", NO_KEY: "no_key", KEY_REJECTED: "key_rejected",
    NEED_USER: "need_user", FILE_LOCKED: "file_locked", DEPS: "deps", REMOTE_FAILED: "remote_failed",
}

_state = {"json": False, "report": {}, "error": None}


def setup_utf8():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def report(**kw):
    """记下机读结果里的字段；同名键后写的覆盖先写的。"""
    _state["report"].update(kw)


def fail(code, msg):
    """打印消息到 stderr 并按类别退出。"""
    _state["error"] = msg
    print(msg, file=sys.stderr, flush=True)
    raise SystemExit(code)


def run(main):
    """脚本入口：统一 UTF-8、处理 --json、把各种退出方式归到统一退出码。"""
    setup_utf8()
    if "--json" in sys.argv[1:]:
        sys.argv = [sys.argv[0]] + [x for x in sys.argv[1:] if x != "--json"]
        _state["json"] = True
    code = OK
    try:
        res = main()
        if isinstance(res, int):
            code = res
    except SystemExit as e:
        if isinstance(e.code, str):
            _state["error"] = _state["error"] or e.code
            print(e.code, file=sys.stderr, flush=True)
            code = ERROR
        else:
            code = int(e.code or 0)
            if code == USAGE and not _state["error"]:
                _state["error"] = "参数写错了，用法见上面的说明（或加 -h 查看）"
    except KeyboardInterrupt:
        _state["error"] = "被中断"
        code = ERROR
    except Exception as e:  # noqa: BLE001
        _state["error"] = "%s: %s" % (type(e).__name__, e)
        traceback.print_exc()
        code = ERROR
    if _state["json"]:
        out = dict(_state["report"])
        out.update({
            "script": os.path.basename(sys.argv[0]),
            "ok": code == OK,
            "exit": code,
            "exit_name": NAMES.get(code, "error"),
            "error": _state["error"],
        })
        print(json.dumps(out, ensure_ascii=False))
    if code != OK:
        raise SystemExit(code)
