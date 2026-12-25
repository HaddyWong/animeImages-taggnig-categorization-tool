"""Compatibility launcher for the review workbench."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger.review_web import main


if __name__ == "__main__":
    main()
