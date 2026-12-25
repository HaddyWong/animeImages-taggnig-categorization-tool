import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import tagger


class TaggerErrorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.raw = self.root / "raw"
        self.raw.mkdir()
        self.out = self.root / "out.csv"

    def tearDown(self):
        self.temp.cleanup()

    def image(self, name):
        path = self.raw / name
        Image.new("RGB", (8, 8), "white").save(path)
        return path

    def run_main(self, pipeline):
        argv = ["tagger", "--input", str(self.raw), "--out", str(self.out)]
        with patch.object(tagger, "PROJECT_ROOT", self.root), \
             patch.object(tagger, "ensure_dirs"), \
             patch.object(tagger, "load_tagger", return_value=pipeline), \
             patch.object(tagger, "pipeline_threshold", return_value={}), \
             patch.object(sys, "argv", argv):
            return tagger.main()

    def rows(self, path):
        with path.open(encoding="utf-8-sig", newline="") as f:
            return {Path(r["file"]).name: r for r in csv.DictReader(f)}

    def test_model_failure_aborts_and_removes_partial_outputs(self):
        self.image("a.jpg")
        self.image("b.jpg")

        class BrokenPipeline:
            def __call__(self, *args, **kwargs):
                raise RuntimeError("simulated GPU failure")

        with self.assertRaisesRegex(RuntimeError, "inference failed"):
            self.run_main(BrokenPipeline())
        self.assertFalse(self.out.exists())
        self.assertFalse((self.root / "review_out.csv").exists())
        self.assertEqual(list(self.root.glob("*.part")), [])

    def test_failure_after_a_successful_image_still_leaves_no_csv(self):
        self.image("a.jpg")
        self.image("b.jpg")
        calls = {"n": 0}

        class FlakyPipeline:
            def __call__(self, *args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise RuntimeError("second image failed")
                return {"general": {}, "character": {}, "style": {},
                        "copyright": {}, "rating": {}, "meta": {}}

        with self.assertRaisesRegex(RuntimeError, "second image failed"):
            self.run_main(FlakyPipeline())
        self.assertEqual(calls["n"], 2)
        self.assertFalse(self.out.exists())

    def test_decode_failure_is_rejected_but_valid_images_continue(self):
        (self.raw / "bad.jpg").write_bytes(b"not an image")
        self.image("good.jpg")

        class Pipeline:
            def __call__(self, *args, **kwargs):
                return {
                    "general": {"tag1": 0.9, "tag2": 0.9, "tag3": 0.9,
                                "tag4": 0.9, "tag5": 0.9},
                    "character": {"character": 0.9}, "style": {},
                    "copyright": {}, "rating": {"rating:s": 0.9}, "meta": {},
                }

        self.assertEqual(self.run_main(Pipeline()), 0)
        rows = self.rows(self.out)
        self.assertEqual(rows["bad.jpg"]["status"], "reject")
        self.assertIn("corrupt_or_unreadable", rows["bad.jpg"]["reasons"])
        self.assertEqual(rows["good.jpg"]["status"], "auto_accept")
        self.assertTrue((self.root / "review_out.csv").is_file())


if __name__ == "__main__":
    unittest.main()
