"""Compatibility launcher: see anime_tagger/gpu_setup.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger.gpu_setup import main

if __name__ == "__main__":
    sys.exit(main())
