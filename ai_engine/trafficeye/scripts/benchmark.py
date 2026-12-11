"""Re-export benchmark CLI for `python -m trafficeye.scripts.benchmark`."""

import sys
from pathlib import Path

_AI_ENGINE_DIR = str(Path(__file__).resolve().parents[2])
if _AI_ENGINE_DIR not in sys.path:
    sys.path.insert(0, _AI_ENGINE_DIR)

from scripts.benchmark import main

if __name__ == "__main__":
    main()
