import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import db


class DatabaseRegressionTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def tearDown(self):
        self.conn.close()

    def test_norm_row_accepts_fresh_and_legacy_ai_columns(self):
        for signal in ("none", "likely_ai", "high_ai", "ai_assisted"):
            with self.subTest(signal=signal):
                row = db.norm_row({"file": "C:/raw/new.jpg", "ai_signal": signal, "raw_scores": "{}"})
                self.assertEqual(row["ai_signal"], signal)
                self.assertIn("rating_verdict", row)
        legacy = db.norm_row({"file": "C:/raw/old.jpg", "raw_scores": "{}"})
        self.assertEqual(legacy["ai_signal"], "none")
        self.assertIn("rating_verdict", legacy)

    def test_import_csv_supports_new_and_legacy_rows(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "input.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["file", "ai_signal", "raw_scores"])
                writer.writeheader()
                writer.writerow({"file": "C:/raw/new.jpg", "ai_signal": "none", "raw_scores": "{}"})
                writer.writerow({"file": "C:/raw/old.jpg", "ai_signal": "", "raw_scores": "{}"})
            self.assertEqual(db.import_csv(self.conn, path), 2)
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0], 2)

    def test_import_csv_rolls_back_all_rows_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "input.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["file", "ai_signal"])
                writer.writeheader()
                writer.writerow({"file": "C:/raw/first.jpg", "ai_signal": "none"})
                writer.writerow({"file": "C:/raw/second.jpg", "ai_signal": "none"})
            original = db.upsert_row
            calls = {"n": 0}

            def fail_second(*args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise RuntimeError("simulated import failure")
                return original(*args, **kwargs)

            with patch.object(db, "upsert_row", side_effect=fail_second):
                with self.assertRaisesRegex(RuntimeError, "simulated"):
                    db.import_csv(self.conn, path)
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0], 0)

    def test_human_undo_cannot_touch_archive_history(self):
        image_id = db.upsert_row(self.conn, {"file": "C:/raw/a.jpg", "human_status": "pass"})
        db.archive_commit(
            self.conn,
            "BARCHIVE",
            [{"from": "C:/raw/a.jpg", "to": "C:/arch/date/char/pass/a.jpg",
              "dest": "date/char/pass/a.jpg"}],
            archive_root="C:/arch",
        )
        with self.assertRaisesRegex(ValueError, "not a human-state"):
            db.undo_state_batch(self.conn, "BARCHIVE")
        row = self.conn.execute("SELECT file,archived,archive_group FROM images WHERE id=?",
                                (image_id,)).fetchone()
        self.assertEqual(row["file"], "C:/arch/date/char/pass/a.jpg")
        self.assertEqual(row["archived"], 1)
        self.assertEqual(row["archive_group"], "pass")

    def test_human_undo_restores_values_and_detects_newer_changes(self):
        image_id = db.upsert_row(self.conn, {"file": "C:/raw/a.jpg"})
        batch = db.set_state(self.conn, [image_id], {"human_status": "pass", "human_rating": "rating:q"})
        self.assertEqual(db.undo_state_batch(self.conn, batch), 2)
        row = self.conn.execute("SELECT human_status,human_rating FROM images WHERE id=?",
                                (image_id,)).fetchone()
        self.assertEqual((row["human_status"], row["human_rating"]), ("", ""))

        first = db.set_state(self.conn, [image_id], {"human_status": "pass"})
        db.set_state(self.conn, [image_id], {"human_status": "reject"})
        with self.assertRaisesRegex(ValueError, "changed after"):
            db.undo_state_batch(self.conn, first)
        self.assertEqual(self.conn.execute("SELECT human_status FROM images WHERE id=?",
                                           (image_id,)).fetchone()[0], "reject")

    def test_partial_archive_undo_only_removes_processed_move(self):
        root = Path("C:/arch")
        ids = []
        moves = []
        for name in ("a.jpg", "b.jpg"):
            src = "C:/raw/" + name
            dst = "C:/arch/date/char/pass/AI/" + name
            ids.append(db.upsert_row(self.conn, {"file": src}))
            moves.append({"from": src, "to": dst, "dest": "date/char/pass/AI/" + name})
        db.archive_commit(self.conn, "BPARTIAL", moves, archive_root=root)
        self.assertEqual(
            {r[0] for r in self.conn.execute("SELECT archive_group FROM images")},
            {"pass/AI"},
        )
        restored = db.undo_archive_batch(self.conn, "BPARTIAL", moves=[moves[0]])
        self.assertEqual(len(restored), 1)
        rows = self.conn.execute("SELECT archived,file FROM images ORDER BY id").fetchall()
        self.assertEqual([r["archived"] for r in rows], [0, 1])
        self.assertEqual(rows[0]["file"], "C:/raw/a.jpg")
        self.assertEqual(rows[1]["file"], "C:/arch/date/char/pass/AI/b.jpg")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM archive_moves WHERE batch_id='BPARTIAL'").fetchone()[0], 1)

    def test_archive_commit_rejects_unregistered_file_atomically(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            db.archive_commit(
                self.conn,
                "BMISSING",
                [{"from": "C:/raw/missing.jpg", "to": "C:/arch/date/char/pass/missing.jpg",
                  "dest": "date/char/pass/missing.jpg"}],
                archive_root="C:/arch",
            )
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM archive_moves").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
