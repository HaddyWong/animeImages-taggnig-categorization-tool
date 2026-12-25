"""Compatibility exports and launcher for the SQLite storage layer."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger.db import *  # noqa: F401,F403
from anime_tagger.db import main


if __name__ == "__main__":
    main()
