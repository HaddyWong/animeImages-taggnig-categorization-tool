import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import db
from anime_tagger import review_web as web


class ArchiveApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name) / "data"
        self.raw = self.data / "raw"
        self.archived = self.data / "archived"
        self.tagged = self.data / "tagged"
        for directory in (self.raw, self.archived, self.tagged, self.data / "thumbs"):
            directory.mkdir(parents=True, exist_ok=True)
        self.conn = db.connect(self.data / "tagger.db")
        self.old_globals = {name: getattr(web, name) for name in (
            "TAG_DIR", "THUMB_DIR", "RAW_DIR", "ARCHIVE_DIR", "ARCHIVE_LOG", "DB_CONN", "DB_PATH", "LANG")}
        web.TAG_DIR = self.tagged
        web.THUMB_DIR = self.data / "thumbs"
        web.RAW_DIR = self.raw
        web.ARCHIVE_DIR = self.archived
        web.ARCHIVE_LOG = self.archived / "_archive_log.jsonl"
        web.DB_CONN = self.conn
        web.DB_PATH = self.data / "tagger.db"
        web.LANG = "zh"
        self.server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.conn.close()
        for name, value in self.old_globals.items():
            setattr(web, name, value)
        self.temp.cleanup()

    def request(self, path, payload=None, method=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def add_image(self, name):
        path = self.raw / name
        path.write_bytes(("image-" + name).encode("ascii"))
        image_id = db.upsert_row(self.conn, {"file": str(path), "ai_signal": "none"})
        self.conn.commit()
        return image_id, path

    def archive(self, batch, items):
        return self.request("/api/archive", {"batch_id": batch, "items": items})

    def test_archive_allows_valid_items_when_another_item_is_invalid(self):
        first_id, first = self.add_image("a.jpg")
        second_id, second = self.add_image("b.jpg")
        status, result = self.archive("BONE", [
            {"file": str(first), "dest": "date/char/pass/a.jpg"},
            {"file": str(second), "dest": "../outside/b.jpg"},
        ])
        self.assertEqual(status, 200)
        self.assertEqual((len(result["moved"]), len(result["errors"])), (1, 1))
        archived_file = self.archived / "date" / "char" / "pass" / "a.jpg"
        self.assertFalse(first.exists())
        self.assertTrue(archived_file.is_file())
        self.assertTrue(second.is_file())
        rows = self.conn.execute("SELECT archived,file FROM images ORDER BY id").fetchall()
        self.assertEqual([r["archived"] for r in rows], [1, 0])
        self.assertEqual(rows[0]["file"], str(archived_file))
        self.assertEqual(len(web.archive_entries()), 1)

    def test_db_failure_compensates_file_and_log(self):
        image_id, source = self.add_image("a.jpg")
        with patch.object(web.tagger_db, "archive_commit", side_effect=RuntimeError("database unavailable")):
            status, result = self.archive("BFAIL", [
                {"file": str(source), "dest": "date/char/pass/a.jpg"},
            ])
        self.assertEqual(status, 200)
        self.assertEqual((len(result["moved"]), len(result["errors"])), (0, 1))
        self.assertTrue(source.is_file())
        self.assertFalse((self.archived / "date" / "char" / "pass" / "a.jpg").exists())
        row = self.conn.execute("SELECT file,archived FROM images WHERE id=?", (image_id,)).fetchone()
        self.assertEqual((row["file"], row["archived"]), (str(source), 0))
        self.assertEqual(web.archive_entries(), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM archive_moves").fetchone()[0], 0)

    def test_partial_undo_keeps_failed_file_db_row_and_log_aligned(self):
        first_id, first = self.add_image("a.jpg")
        second_id, second = self.add_image("b.jpg")
        _, archived_result = self.archive("BUNDO", [
            {"file": str(first), "dest": "date/char/pass/a.jpg"},
            {"file": str(second), "dest": "date/char/pass/b.jpg"},
        ])
        self.assertEqual(len(archived_result["moved"]), 2)
        second_archived = self.archived / "date" / "char" / "pass" / "b.jpg"
        second.write_bytes(b"conflicting raw file")
        status, result = self.request("/api/undo_archive", {"batch_id": "BUNDO"})
        self.assertEqual(status, 200)
        self.assertEqual((len(result["restored"]), len(result["errors"])), (1, 1))
        self.assertTrue(first.is_file())
        self.assertTrue(second_archived.is_file())
        rows = self.conn.execute("SELECT archived,file FROM images ORDER BY id").fetchall()
        self.assertEqual([r["archived"] for r in rows], [0, 1])
        self.assertEqual(rows[0]["file"], str(first))
        self.assertEqual(rows[1]["file"], str(second_archived))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM archive_moves WHERE batch_id='BUNDO'").fetchone()[0], 1)
        logs = web.archive_entries()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["to"], str(second_archived))

    def test_history_and_undo_api_exclude_archive_batches(self):
        image_id, source = self.add_image("a.jpg")
        _, archive_result = self.archive("BHISTORY", [
            {"file": str(source), "dest": "date/char/pass/a.jpg"},
        ])
        self.assertEqual(len(archive_result["moved"]), 1)
        human_batch = db.set_state(self.conn, [image_id], {"human_status": "pass"})
        status, history = self.request("/api/history")
        self.assertEqual(status, 200)
        self.assertEqual([b["batch_id"] for b in history["batches"]], [human_batch])
        status, result = self.request("/api/undo_state", {"batch_id": "BHISTORY"})
        self.assertEqual(status, 400)
        self.assertIn("not a human-state", result["error"])
        self.assertEqual(self.conn.execute("SELECT archived FROM images WHERE id=?",
                                           (image_id,)).fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
