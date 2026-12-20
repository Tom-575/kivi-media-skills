import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from base import Adapter, run_adapter  # noqa: E402

if __name__ == "__main__":
    run_adapter(Adapter("whiteboard-teacher-motion"))
