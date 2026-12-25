import csv
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import db
from anime_tagger import review_web as web


class ExportIndexScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name) / "data"
        for directory in ("raw", "archived", "tagged", "thumbs", "index"):
            (self.data / directory).mkdir(parents=True, exist_ok=True)
        self.conn = db.connect(self.data / "tagger.db")
        self.ids = {}
        specs = [
            ("a.jpg", "char_a", "style_a|shared_style", "looking_at_viewer|sitting|tag_a"),
            ("b.jpg", "char_b", "style_b|shared_style", "looking_at_viewer|standing|tag_b"),
            ("c.jpg", "", "style_c", "tag_c"),
        ]
        for name, char, style, general in specs:
            path = self.data / "raw" / name
            path.write_bytes(("image-" + name).encode("ascii"))
            self.ids[name] = db.upsert_row(self.conn, {
                "file": str(path), "top_character": char, "char_score": 0.9 if char else 0.0,
                "style_tags": style, "general_tags": general, "ai_signal": "none",
            })
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def read_index(self, out_dir, name):
        with (out_dir / ("index_%s.csv" % name)).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_three_library_respects_row_scope(self):
        all_lib = db.three_library(self.conn)
        self.assertEqual({r["name"] for r in all_lib["character"]}, {"char_a", "char_b"})
        self.assertIn("style_a", {r["name"] for r in all_lib["style"]})
        self.assertIn("looking_at_viewer", {r["name"] for r in all_lib["pose"]})

        subset = db.query_images(self.conn, {"ids": [self.ids["a.jpg"]]})["rows"]
        sub_lib = db.three_library(self.conn, rows=subset)
        self.assertEqual([r["name"] for r in sub_lib["character"]], ["char_a"])
        self.assertEqual({r["name"] for r in sub_lib["style"]}, {"style_a", "shared_style"})
        self.assertEqual({r["name"] for r in sub_lib["pose"]}, {"looking_at_viewer", "sitting"})

        empty_lib = db.three_library(self.conn, rows=[])
        self.assertEqual(empty_lib, {"character": [], "style": [], "pose": []})

    def test_export_three_library_writes_only_scoped_tags(self):
        out = self.data / "index"
        subset = db.query_images(self.conn, {"ids": [self.ids["b.jpg"]]})["rows"]
        db.export_three_library(self.conn, out, rows=subset)
        self.assertEqual([r["name"] for r in self.read_index(out, "character")], ["char_b"])
        self.assertEqual({r["name"] for r in self.read_index(out, "style")}, {"style_b", "shared_style"})
        self.assertEqual({r["name"] for r in self.read_index(out, "pose")},
                         {"looking_at_viewer", "standing"})

    def test_api_export_index_honors_filtered_scope(self):
        old_globals = {name: getattr(web, name) for name in (
            "BASE_DIR", "TAG_DIR", "THUMB_DIR", "RAW_DIR", "ARCHIVE_DIR",
            "ARCHIVE_LOG", "DB_CONN", "DB_PATH", "LANG")}
        web.BASE_DIR = Path(self.temp.name)
        web.TAG_DIR = self.data / "tagged"
        web.THUMB_DIR = self.data / "thumbs"
        web.RAW_DIR = self.data / "raw"
        web.ARCHIVE_DIR = self.data / "archived"
        web.ARCHIVE_LOG = self.data / "archived" / "_archive_log.jsonl"
        web.DB_CONN = self.conn
        web.DB_PATH = self.data / "tagger.db"
        web.LANG = "zh"
        server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = "http://127.0.0.1:%d/api/export_index" % server.server_address[1]
        try:
            def post(payload):
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                             method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as response:
                    return json.loads(response.read().decode("utf-8"))

            subset = post({"scope": "filtered", "ids": [self.ids["a.jpg"]]})
            self.assertEqual(subset["scope"], "filtered")
            self.assertEqual(subset["base_rows"], 1)
            self.assertEqual(subset["counts"], {"character": 1, "style": 2, "pose": 2})
            self.assertEqual([r["name"] for r in self.read_index(self.data / "index", "character")],
                             ["char_a"])

            full = post({"scope": "all"})
            self.assertEqual(full["scope"], "all")
            self.assertEqual(full["base_rows"], 3)
            self.assertEqual(full["counts"], {"character": 2, "style": 4, "pose": 3})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            for name, value in old_globals.items():
                setattr(web, name, value)


if __name__ == "__main__":
    unittest.main()
