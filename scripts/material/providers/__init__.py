"""发现层 provider 包。

每个 provider 模块提供 `seeds(source, limit=0) -> list[dict]`，把用户输入变成统一的种子列表。
新增搜索引擎（last30days、agent-reach 等）时，在本目录加一个同名模块即可。
"""
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def available():
    return sorted(p.stem for p in HERE.glob("*.py") if p.stem != "__init__")


def load(name):
    if name not in available():
        raise KeyError("未知 provider：%s（可用：%s）" % (name, ", ".join(available())))
    return importlib.import_module("providers.%s" % name.replace("-", "_"))
