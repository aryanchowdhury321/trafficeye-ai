"""Re-export run_on_video for `python -m trafficeye.scripts.run_on_video`."""

import sys
from pathlib import Path

_AI_ENGINE_DIR = str(Path(__file__).resolve().parents[2])
if _AI_ENGINE_DIR not in sys.path:
    sys.path.insert(0, _AI_ENGINE_DIR)

from scripts.run_on_video import main

if __name__ == "__main__":
    main()
