"""Compatibility launcher for archive metadata backfill."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger.backfill import main


if __name__ == "__main__":
    main()
