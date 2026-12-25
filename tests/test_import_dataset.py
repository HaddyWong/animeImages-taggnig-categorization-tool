import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import db


class ImportDatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.library = self.root / "library"
        self.conn = db.connect(":memory:")

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def make_same_basename_files(self):
        for folder, content in (("a", b"image-a"), ("b", b"image-b")):
            path = self.source / folder
            path.mkdir(parents=True)
            (path / "a.jpg").write_bytes(content)
        mapping = self.root / "mapping.csv"
        mapping.write_text("file,tags\na/a.jpg,tag_a\nb/a.jpg,tag_b\n", encoding="utf-8")
        return mapping

    def test_same_basename_files_keep_their_own_tags(self):
        mapping = self.make_same_basename_files()
        db.import_dataset(self.conn, self.source, "batch", csv_path=str(mapping),
                          library_dir=self.library)
        rows = self.conn.execute("SELECT general_tags FROM images ORDER BY general_tags").fetchall()
        self.assertEqual([r["general_tags"] for r in rows], ["tag_a", "tag_b"])
        self.assertEqual(len(list(self.library.glob("*.jpg"))), 2)

    def test_reimport_reuses_content_and_does_not_duplicate(self):
        mapping = self.make_same_basename_files()
        first = db.import_dataset(self.conn, self.source, "batch", csv_path=str(mapping),
                                 library_dir=self.library)
        second = db.import_dataset(self.conn, self.source, "batch", csv_path=str(mapping),
                                  library_dir=self.library)
        self.assertEqual(first["copied"], 2)
        self.assertEqual(second["copied"], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0], 2)
        self.assertEqual(len(list(self.library.glob("*.jpg"))), 2)

    def test_ambiguous_basename_rolls_back_files_and_database(self):
        mapping = self.make_same_basename_files()
        mapping.write_text("file,tags\na.jpg,tag_a\nb/a.jpg,tag_b\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ambiguous basename"):
            db.import_dataset(self.conn, self.source, "batch", csv_path=str(mapping),
                              library_dir=self.library)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM datasets WHERE name='batch'").fetchone()[0], 0)
        self.assertEqual(list(self.library.glob("*.jpg")), [])

    def test_retag_preserves_existing_original_file(self):
        image_id = db.upsert_row(self.conn, {"file": "C:/raw/a.jpg", "ai_signal": "none"})
        db.archive_commit(
            self.conn, "B1",
            [{"from": "C:/raw/a.jpg", "to": "C:/arch/date/char/pass/a.jpg",
              "dest": "date/char/pass/a.jpg"}], archive_root="C:/arch")
        csv_path = self.root / "retag.csv"
        csv_path.write_text("file,ai_signal\nC:/arch/date/char/pass/a.jpg,none\n", encoding="utf-8")
        db.import_csv(self.conn, csv_path, archive_root="C:/arch")
        self.assertEqual(self.conn.execute(
            "SELECT original_file FROM images WHERE id=?", (image_id,)).fetchone()[0], "C:/raw/a.jpg")


if __name__ == "__main__":
    unittest.main()
