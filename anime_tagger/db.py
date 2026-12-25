"""SQLite storage layer for the anime dataset review workbench.

Database lives at data/tagger.db (local runtime data, excluded from git).
CSV remains an import/export interchange format; SQLite is the single source
of truth for paths, auto tags, human decisions, history and archive moves.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import time
import uuid
from pathlib import Path

from .constants import IMAGE_EXTS, PROJECT_ROOT

BASE = PROJECT_ROOT
DB_PATH = BASE / "data" / "tagger.db"
SCHEMA_VERSION = 3

OWN_DATASET = "own"

CSV_COLS = [
    "file", "status", "reasons", "top_character", "char_score",
    "runner_up_character", "runner_up_score", "top_style", "style_score",
    "rating", "rating_score", "general_tag_count", "general_tags",
    "style_tags", "copyright_tags", "character_candidates",
    "ai_generated_score", "ai_assisted_score", "official_art_score",
    "photo_medium_score", "ai_signal", "raw_scores",
    "human_status", "human_note", "human_rating", "original_file",
    "archive_group", "archived", "dataset", "trained",
]
NUM_COLS = {
    "char_score", "runner_up_score", "style_score", "rating_score",
    "general_tag_count", "ai_generated_score", "ai_assisted_score",
    "official_art_score", "photo_medium_score",
}

E_TAGS = {'pussy', 'penis', 'anus', 'vaginal', 'anal', 'fellatio', 'cum',
          'ejaculation', 'completely_nude', 'penetration', 'sex',
          'masturbation', 'handjob', 'vaginal_insertion', 'oral_sex', 'peeing'}
Q_TAGS = {'micro_bikini', 'bikini', 'areola_slip', 'nipple_slip', 'shirt_lift',
          'self_wedgie', 'wedgie', 'lingerie', 'babydoll', 'thong', 'panties',
          'nipples', 'open_shirt', 'skirt_lift'}
RATING_CONSENSUS, MARGIN_HARD, MARGIN_SOFT = 0.41, 0.10, 0.30
GROUP_MAP = {"通过": "pass", "待定": "review", "剔除": "reject",
             "pass": "pass", "review": "review", "reject": "reject"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS images (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  file TEXT NOT NULL UNIQUE,
  original_file TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT '',
  reasons TEXT NOT NULL DEFAULT '',
  top_character TEXT NOT NULL DEFAULT '',
  char_score REAL NOT NULL DEFAULT 0,
  runner_up_character TEXT NOT NULL DEFAULT '',
  runner_up_score REAL NOT NULL DEFAULT 0,
  top_style TEXT NOT NULL DEFAULT '',
  style_score REAL NOT NULL DEFAULT 0,
  rating TEXT NOT NULL DEFAULT '',
  rating_score REAL NOT NULL DEFAULT 0,
  rating_verdict TEXT NOT NULL DEFAULT '',
  general_tag_count INTEGER NOT NULL DEFAULT 0,
  general_tags TEXT NOT NULL DEFAULT '',
  style_tags TEXT NOT NULL DEFAULT '',
  copyright_tags TEXT NOT NULL DEFAULT '',
  character_candidates TEXT NOT NULL DEFAULT '',
  ai_generated_score REAL NOT NULL DEFAULT 0,
  ai_assisted_score REAL NOT NULL DEFAULT 0,
  official_art_score REAL NOT NULL DEFAULT 0,
  photo_medium_score REAL NOT NULL DEFAULT 0,
  ai_signal TEXT NOT NULL DEFAULT 'none',
  raw_scores TEXT NOT NULL DEFAULT '',
  human_status TEXT NOT NULL DEFAULT '',
  human_note TEXT NOT NULL DEFAULT '',
  human_rating TEXT NOT NULL DEFAULT '',
  archive_group TEXT NOT NULL DEFAULT '',
  archived INTEGER NOT NULL DEFAULT 0,
  dataset TEXT NOT NULL DEFAULT '',
  trained INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_images_order ON images(human_status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_images_archived ON images(archived);
CREATE INDEX IF NOT EXISTS idx_images_char ON images(top_character);
CREATE INDEX IF NOT EXISTS idx_images_trained ON images(trained);
CREATE TABLE IF NOT EXISTS datasets (
  name TEXT PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'own',
  note TEXT NOT NULL DEFAULT '',
  train_status TEXT NOT NULL DEFAULT 'none',
  trained_at TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS image_tags (
  image_id INTEGER NOT NULL,
  category TEXT NOT NULL,
  tag TEXT NOT NULL,
  score REAL NOT NULL DEFAULT 0,
  PRIMARY KEY (image_id, category, tag)
);
CREATE INDEX IF NOT EXISTS idx_tags_lookup ON image_tags(category, tag, score DESC);
CREATE TABLE IF NOT EXISTS state_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  image_id INTEGER NOT NULL,
  field TEXT NOT NULL,
  old_value TEXT NOT NULL DEFAULT '',
  new_value TEXT NOT NULL DEFAULT '',
  batch_id TEXT NOT NULL DEFAULT '',
  ts TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'ui'
);
CREATE INDEX IF NOT EXISTS idx_history_batch ON state_history(batch_id);
CREATE TABLE IF NOT EXISTS archive_moves (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id TEXT NOT NULL,
  from_path TEXT NOT NULL,
  to_path TEXT NOT NULL,
  dest TEXT NOT NULL,
  ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_moves_batch ON archive_moves(batch_id);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  action TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  row_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC);
CREATE TABLE IF NOT EXISTS export_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  filename TEXT NOT NULL,
  scope TEXT NOT NULL DEFAULT '',
  filters TEXT NOT NULL DEFAULT '',
  row_count INTEGER NOT NULL DEFAULT 0
);
"""


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()) + ".%03d" % (int(time.time() * 1000) % 1000)


def connect(db_path=DB_PATH):
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA foreign_keys=ON")
    init_db(conn)
    return conn


def init_db(conn):
    has_images = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='images'").fetchone()
    if has_images:
        _upgrade(conn)  # add missing columns before indexes reference them
    conn.executescript(SCHEMA)
    if not has_images:
        _upgrade(conn)  # fresh DB: register version + own dataset
    conn.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
    conn.commit()


def _upgrade(conn):
    """Migrate an existing database to the current schema version."""
    ver = 0
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        ver = int(row[0]) if row else 0
    except sqlite3.Error:
        pass
    if ver >= SCHEMA_VERSION:
        return
    cols = {r[1] for r in conn.execute("PRAGMA table_info(images)").fetchall()}
    if "dataset" not in cols:
        conn.execute("ALTER TABLE images ADD COLUMN dataset TEXT NOT NULL DEFAULT ''")
    if "trained" not in cols:
        conn.execute("ALTER TABLE images ADD COLUMN trained INTEGER NOT NULL DEFAULT 0")
    conn.execute("""CREATE TABLE IF NOT EXISTS audit_log (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ts TEXT NOT NULL,
      action TEXT NOT NULL,
      detail TEXT NOT NULL DEFAULT '',
      row_count INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC)")
    conn.execute("""CREATE TABLE IF NOT EXISTS export_history (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ts TEXT NOT NULL,
      filename TEXT NOT NULL,
      scope TEXT NOT NULL DEFAULT '',
      filters TEXT NOT NULL DEFAULT '',
      row_count INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("UPDATE images SET dataset=? WHERE dataset=''", (OWN_DATASET,))
    conn.execute("CREATE TABLE IF NOT EXISTS datasets (\n"
                 "  name TEXT PRIMARY KEY,\n"
                 "  source TEXT NOT NULL DEFAULT 'own',\n"
                 "  note TEXT NOT NULL DEFAULT '',\n"
                 "  train_status TEXT NOT NULL DEFAULT 'none',\n"
                 "  trained_at TEXT NOT NULL DEFAULT '',\n"
                 "  created_at TEXT NOT NULL DEFAULT ''\n"
                 ")")
    conn.execute("INSERT OR IGNORE INTO datasets(name,source,note,created_at) VALUES(?,?,?,?)",
                 (OWN_DATASET, "own", "original local data", now()))
    conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
    conn.commit()


def rating_verdict(row):
    """Mirror of review_gui.py ratingInfo() cls, stored for SQL filtering."""
    try:
        d = (json.loads(row.get("raw_scores") or "{}").get("rating")) or {}
    except Exception:
        d = {}
    s, q, e = float(d.get("rating:s") or 0), float(d.get("rating:q") or 0), float(d.get("rating:e") or 0)
    if not (s or q or e):
        return "none"
    arr = sorted([("s", s), ("q", q), ("e", e)], key=lambda x: -x[1])
    top, second = arr[0], arr[1]
    margin = top[1] - second[1]
    tags = set(filter(None, (row.get("general_tags") or "").split("|")))
    tag_side = "e" if (tags & E_TAGS) else ("q" if (tags & Q_TAGS) else "s")
    if top[1] < RATING_CONSENSUS:
        return "warn"
    if margin < MARGIN_HARD:
        return "bad"
    if tag_side == "e" and top[0] != "e":
        return "bad"
    if top[0] == "e" and not (tags & E_TAGS):
        return "warn"
    if margin < MARGIN_SOFT:
        return "warn"
    return "ok"


def norm_row(raw):
    out = {}
    for k in CSV_COLS:
        v = raw.get(k, "")
        if k in NUM_COLS:
            try:
                v = float(v) if k != "general_tag_count" else int(float(v or 0))
            except (TypeError, ValueError):
                v = 0
        if k == "trained":
            v = 1 if str(v).strip().lower() in ("1", "true", "yes") else 0
        if k == "archived":
            try:
                v = int(float(v)) if str(v).strip() != "" else 0
            except (TypeError, ValueError):
                v = 0
        out[k] = "" if v is None else v
    if not out["ai_signal"]:
        g, a = out["ai_generated_score"], out["ai_assisted_score"]
        out["ai_signal"] = "high_ai" if g >= 0.8 else "likely_ai" if g >= 0.5 else \
            "ai_assisted" if (a >= 0.5 or (a >= 0.25 and g >= 0.20)) else "none"
    out["rating_verdict"] = str(raw.get("rating_verdict") or "")
    if not out["rating_verdict"]:
        out["rating_verdict"] = rating_verdict(out)
    if not out.get("dataset"):
        out["dataset"] = OWN_DATASET
    return out


def sync_tags(conn, image_id, row):
    conn.execute("DELETE FROM image_tags WHERE image_id=?", (image_id,))
    pairs = []
    for cat, field in (("general", "general_tags"), ("style", "style_tags"),
                       ("copyright", "copyright_tags"), ("character", "character_candidates")):
        for tag in filter(None, str(row.get(field) or "").split("|")):
            pairs.append((image_id, cat, tag.strip(), 0.0))
    try:
        scores = json.loads(row.get("raw_scores") or "{}")
        for cat, items in scores.items():
            if isinstance(items, dict):
                for tag, val in items.items():
                    if isinstance(val, (int, float)):
                        pairs.append((image_id, cat, tag, float(val)))
    except Exception:
        pass
    if pairs:
        conn.executemany(
            "INSERT OR REPLACE INTO image_tags(image_id,category,tag,score) VALUES(?,?,?,?)",
            pairs)


def upsert_row(conn, raw, preserve_human=True, source="import", archive_root=None, touch=True):
    """Insert or update one image by file path; auto fields refresh, human fields protected."""
    row = norm_row(raw)
    fp = str(row["file"] or "").strip()
    if not fp:
        return None
    if archive_root is not None:
        try:
            Path(fp).resolve().relative_to(Path(archive_root).resolve())
            row["archived"] = 1
        except ValueError:
            pass
    ts = now()
    existing = conn.execute("SELECT * FROM images WHERE file=?", (fp,)).fetchone()
    if existing is None:
        orig = str(row.get("original_file") or "")
        if orig:
            alt = conn.execute("SELECT * FROM images WHERE file=?", (orig,)).fetchone()
            if alt is not None:
                conn.execute("UPDATE images SET file=?,original_file=?,updated_at=? WHERE id=?",
                             (fp, alt["original_file"] or orig, ts, alt["id"]))
                existing = alt
    if existing is None:
        row["created_at"] = ts
        row["updated_at"] = ts
        cols = list(CSV_COLS) + ["rating_verdict"]
        conn.execute("INSERT INTO images(%s) VALUES(%s)" % (",".join(cols), ",".join("?" for _ in cols)),
                     [row.get(c, "") for c in cols])
        image_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        sync_tags(conn, image_id, row)
        return image_id

    image_id = existing["id"]
    updates = {}
    for k in CSV_COLS:
        if k in ("file", "created_at", "updated_at"):
            continue
        if k == "original_file" and existing[k]:
            continue
        if k in ("human_status", "human_note", "human_rating") and preserve_human:
            if not row.get(k):
                continue
            if existing[k] and k != "human_note":
                continue
        if k == "archived" and existing[k]:
            continue
        if existing[k] != row.get(k):
            updates[k] = row.get(k)
    updates["rating_verdict"] = row["rating_verdict"] if "rating_verdict" not in updates else updates["rating_verdict"]
    if updates:
        if touch:
            updates["updated_at"] = ts
        conn.execute("UPDATE images SET %s WHERE id=?" % ",".join("%s=?" % k for k in updates),
                     list(updates.values()) + [image_id])
        for k, v in updates.items():
            if k in ("human_status", "human_note", "human_rating", "archived", "file"):
                conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                             (image_id, k, str(existing[k]), str(v), "", ts, source))
        if "general_tags" in updates or "raw_scores" in updates:
            sync_tags(conn, image_id, row)
    return image_id


def read_csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def archive_path_map(conn):
    return {str(Path(r["from_path"]).resolve()): str(Path(r["to_path"]).resolve())
            for r in conn.execute("SELECT from_path,to_path FROM archive_moves")}


def import_csv(conn, path, preserve_human=True, source="import", archive_root=None, path_map=None):
    """Import one CSV atomically; a bad row must not leave a partial transaction."""
    rows = read_csv_rows(path)
    n = 0
    pm = path_map if path_map is not None else archive_path_map(conn)
    with conn:
        for r in rows:
            raw_fp = str(r.get("file") or "")
            key = str(Path(raw_fp).resolve()) if raw_fp else ""
            to = pm.get(key)
            if to:
                r = dict(r)
                r["original_file"] = r.get("original_file") or raw_fp
                r["file"] = to
            if upsert_row(conn, r, preserve_human=preserve_human, source=source,
                          archive_root=archive_root, touch=False):
                n += 1
    return n


SAFE_NAME_RE = re.compile(r"^[\w\-. ()\[\]{}]{1,80}$")


def safe_dataset_name(name):
    name = str(name or "").strip()
    if name.lower() == OWN_DATASET:
        raise ValueError('dataset name "own" is reserved')
    if not SAFE_NAME_RE.match(name):
        raise ValueError("bad dataset name: %r" % name)
    return name


def ensure_dataset(conn, name, source="import", note=""):
    conn.execute("INSERT OR IGNORE INTO datasets(name,source,note,created_at) VALUES(?,?,?,?)",
                 (name, source, note, now()))


def list_datasets(conn):
    rows = conn.execute(
        "SELECT d.name, d.source, d.note, d.train_status, d.trained_at, d.created_at, "
        "COUNT(i.id) AS images, "
        "COALESCE(SUM(CASE WHEN i.trained=1 THEN 1 ELSE 0 END),0) AS trained_count "
        "FROM datasets d LEFT JOIN images i ON i.dataset=d.name "
        "GROUP BY d.name ORDER BY d.created_at DESC, d.name").fetchall()
    return [dict(r) for r in rows]


def mark_trained(conn, name, trained=1, note=""):
    """Mark a whole dataset (incl. own) as trained / untrained, with undoable history."""
    ts = now()
    batch = "T" + uuid.uuid4().hex
    cur = conn.execute("SELECT train_status FROM datasets WHERE name=?", (name,)).fetchone()
    if cur is None:
        raise ValueError("dataset not found: %s" % name)
    rows = conn.execute("SELECT id,trained FROM images WHERE dataset=? AND trained!=?",
                        (name, int(trained))).fetchall()
    for r in rows:
        conn.execute("UPDATE images SET trained=?,updated_at=? WHERE id=?",
                     (int(trained), ts, r["id"]))
        conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) "
                     "VALUES(?,?,?,?,?,?,?)",
                     (r["id"], "trained", str(r["trained"]), str(int(trained)), batch, ts, "train_mark"))
    conn.execute("UPDATE datasets SET train_status=?,trained_at=?,note=CASE WHEN ?!='' THEN ? ELSE note END "
                 "WHERE name=?",
                 ("trained" if trained else "none", ts if trained else "", note, note, name))
    conn.commit()
    return {"changed": len(rows), "batch_id": batch, "name": name, "trained": int(trained)}


def delete_dataset(conn, name):
    """Remove a dataset's database records only; image files on disk are kept."""
    if name == OWN_DATASET:
        raise ValueError("the own dataset cannot be deleted")
    ids = [r["id"] for r in conn.execute("SELECT id FROM images WHERE dataset=?", (name,)).fetchall()]
    if not ids:
        conn.execute("DELETE FROM datasets WHERE name=?", (name,))
        conn.commit()
        return 0
    qmarks = ",".join("?" for _ in ids)
    conn.execute("DELETE FROM image_tags WHERE image_id IN (%s)" % qmarks, ids)
    conn.execute("DELETE FROM state_history WHERE image_id IN (%s)" % qmarks, ids)
    conn.execute("DELETE FROM images WHERE id IN (%s)" % qmarks, ids)
    conn.execute("DELETE FROM datasets WHERE name=?", (name,))
    conn.commit()
    return len(ids)


def unique_copy(src, dest_dir):
    dest = Path(dest_dir) / Path(src).name
    if not dest.exists():
        shutil.copy2(str(src), str(dest))
        return str(dest)
    stem, suffix = dest.stem, dest.suffix
    i = 1
    while True:
        cand = Path(dest_dir) / ("%s_%d%s" % (stem, i, suffix))
        if not cand.exists():
            shutil.copy2(str(src), str(cand))
            return str(cand)
        i += 1


def _map_rating(v):
    s = str(v or "").strip().lower()
    if not s:
        return ""
    if "rating:" in s:
        return s.split()[-1] if " " in s else s
    if s.startswith("e") or s in ("explicit", "nsfw"):
        return "rating:e"
    if s.startswith("q") or s in ("questionable", "sensitive"):
        return "rating:q"
    if s.startswith("s") or s in ("general", "safe"):
        return "rating:s"
    return ""


def scan_import(source_dir, image_exts=None):
    """Preview an external folder: images found and CSV candidates."""
    exts = set(image_exts or IMAGE_EXTS)
    root = Path(source_dir)
    files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts] if root.exists() else []
    csvs = [str(p) for p in root.rglob("*.csv") if p.is_file()] if root.exists() else []
    return {"images": [str(p) for p in files], "csvs": csvs}


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_dataset(conn, source_dir, name, csv_path=None, library_dir=None,
                   copy=True, image_exts=None, preserve_human=True):
    """Import an external folder, matching full paths before unique basenames.

    Copy mode is idempotent within the destination library: identical file
    content is reused instead of creating another ``_1`` copy. Existing
    non-empty original_file values are protected by upsert_row().
    """
    exts = set(image_exts or IMAGE_EXTS)
    name = safe_dataset_name(name)
    root = Path(source_dir)
    if not root.exists():
        raise ValueError("source folder not found: %s" % source_dir)
    lib = Path(library_dir) if library_dir else (BASE / "data" / "library" / name)
    lib.mkdir(parents=True, exist_ok=True)

    files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts]
    dest_of, by_dst, by_name = {}, {}, {}
    hash_to_dest = {}
    if copy:
        for old in lib.rglob("*"):
            if old.is_file() and old.suffix.lower() in exts:
                try:
                    hash_to_dest[file_sha256(old)] = str(old)
                except OSError:
                    continue

    new_files = []
    try:
        for p in files:
            if copy:
                digest = file_sha256(p)
                dst = hash_to_dest.get(digest)
                if not dst or not Path(dst).is_file():
                    dst = unique_copy(str(p), lib)
                    new_files.append(dst)
                    hash_to_dest[digest] = dst
            else:
                dst = str(p.resolve())
            abs_key = str(Path(p).resolve()).lower()
            rel_key = p.relative_to(root).as_posix().lower()
            dest_of[abs_key] = dst
            dest_of[rel_key] = dst
            by_dst[dst] = abs_key
            by_name.setdefault(p.name.lower(), set()).add(dst)
        n_copied = len(new_files)

        with conn:
            ensure_dataset(conn, name, source="import", note=str(source_dir))
            rows = read_csv_rows(csv_path) if csv_path and Path(csv_path).exists() else []
            own_fmt = bool(rows) and "file" in rows[0] and any(
                k in rows[0] for k in ("general_tags", "raw_scores", "status", "top_character"))
            generic_key = next((k for k in ("file", "image_path", "name", "filename")
                                if rows and k in rows[0]), None)
            tag_key = next((k for k in ("tags", "tag_string", "general_tags", "tag")
                            if rows and k in rows[0]), None)

            n_rows, n_with_tags, covered = 0, 0, set()
            if rows and (own_fmt or (generic_key and tag_key)):
                for r in rows:
                    src_fp = str(r.get("file") or r.get(generic_key) or "")
                    src_path = Path(src_fp)
                    if src_path.is_absolute():
                        dst = dest_of.get(str(src_path.resolve()).lower())
                    else:
                        dst = (dest_of.get(str((root / src_path).resolve()).lower())
                               or dest_of.get(src_path.as_posix().lower()))
                        if not dst and src_fp:
                            candidates = by_name.get(src_path.name.lower(), set())
                            if len(candidates) > 1:
                                raise ValueError(
                                    "ambiguous basename in CSV: %s; use its relative folder path" % src_fp)
                            if candidates:
                                dst = next(iter(candidates))
                    if not dst:
                        continue
                    covered.add(by_dst[dst])
                    row = dict(r)
                    row["file"] = dst
                    row["dataset"] = name
                    if not own_fmt:
                        tags = [t.strip() for t in re.split(r"[,;|]+", str(r.get(tag_key) or "")) if t.strip()]
                        row["general_tags"] = "|".join(tags)
                        row["general_tag_count"] = len(tags)
                        row["rating"] = _map_rating(r.get("rating"))
                    if upsert_row(conn, row, preserve_human=preserve_human, source="dataset_import"):
                        n_rows += 1
                        n_with_tags += 1
            bare = [p for p in files if str(Path(p).resolve()).lower() not in covered]

            for p in bare:
                dst = dest_of.get(str(Path(p).resolve()).lower())
                if dst and upsert_row(conn, {"file": dst, "dataset": name},
                                      preserve_human=preserve_human, source="dataset_import"):
                    n_rows += 1
    except BaseException:
        for dst in new_files:
            try:
                Path(dst).unlink()
            except OSError:
                pass
        raise
    return {"name": name, "images": len(files), "copied": n_copied, "rows": n_rows,
            "with_tags": n_with_tags, "library": str(lib), "format": "own" if own_fmt else
            ("generic" if (generic_key and tag_key) else "none")}


def import_archive_log(conn, log_path):
    if not Path(log_path).exists():
        return 0
    n = 0
    for line in Path(log_path).read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if not e.get("from") or not e.get("to"):
            continue
        exists = conn.execute("SELECT 1 FROM archive_moves WHERE from_path=? AND to_path=?",
                              (e["from"], e["to"])).fetchone()
        if exists:
            continue
        conn.execute("INSERT INTO archive_moves(batch_id,from_path,to_path,dest,ts) VALUES(?,?,?,?,?)",
                     (e.get("batch_id", ""), e["from"], e["to"], e.get("dest", ""), e.get("ts", "")))
        n += 1
    conn.commit()
    return n


def backfill_from_archive(conn, archive_root):
    """Archive folder layout is authoritative for human_status and archive_group."""
    root = Path(archive_root).resolve()
    n = 0
    for r in conn.execute("SELECT id,file,archive_group,archived,human_status FROM images").fetchall():
        try:
            parts = Path(r["file"]).resolve().relative_to(root).parts
        except ValueError:
            continue
        if len(parts) < 4:
            continue
        status = GROUP_MAP.get(parts[2], "")
        group = "/".join(parts[2:-1])
        new_status = status or r["human_status"]
        if new_status != r["human_status"] or group != r["archive_group"] or not r["archived"]:
            conn.execute("UPDATE images SET human_status=?,archive_group=?,archived=1,updated_at=? WHERE id=?",
                         (new_status, group, now(), r["id"]))
            if new_status != r["human_status"]:
                conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                             (r["id"], "human_status", r["human_status"], new_status, "", now(), "archive_backfill"))
            n += 1
    conn.commit()
    return n


def migrate(conn, data_dir):
    """One-shot idempotent migration of existing CSVs and archive log."""
    data = Path(data_dir)
    tagged, arch = data / "tagged", data / "archived"
    n_csv = 0
    n_log = import_archive_log(conn, arch / "_archive_log.jsonl")
    pm = archive_path_map(conn)
    if tagged.exists():
        for p in sorted(tagged.glob("*.csv")):
            n_csv += import_csv(conn, p, preserve_human=True, source="migrate",
                                archive_root=arch, path_map=pm)
    n_back = backfill_from_archive(conn, arch)
    return {"csv_rows": n_csv, "log_entries": n_log, "backfilled": n_back,
            "images": conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]}


def row_to_dict(r):
    d = dict(r)
    d["archived"] = int(d.get("archived") or 0)
    d["trained"] = int(d.get("trained") or 0)
    return d


def query_images(conn, filters=None, limit=0):
    f = filters or {}
    where, params = [], []
    if f.get("ids"):
        idlist = [str(x) for x in f["ids"]]
        if idlist:
            where.append("id IN (" + ",".join("?" for _ in idlist) + ")")
            params += idlist
    if f.get("ast"):
        where.append("status=?")
        params.append(f["ast"])
    if f.get("hst") == "__none":
        where.append("(human_status='' OR human_status IS NULL)")
    elif f.get("hst"):
        where.append("human_status=?")
        params.append(f["hst"])
    if f.get("rst") == "__none":
        where.append("COALESCE(NULLIF(human_rating,''), rating)=''")
    elif f.get("rst"):
        where.append("COALESCE(NULLIF(human_rating,''), rating)=?")
        params.append(f["rst"])
    if f.get("tcmin"):
        try:
            where.append("general_tag_count>=?")
            params.append(int(float(f["tcmin"])))
        except (TypeError, ValueError):
            pass
    if f.get("tcmax"):
        try:
            where.append("general_tag_count<=?")
            params.append(int(float(f["tcmax"])))
        except (TypeError, ValueError):
            pass
    if f.get("dfrom"):
        where.append("substr(updated_at,1,10)>=?")
        params.append(f["dfrom"])
    if f.get("dto"):
        where.append("substr(updated_at,1,10)<=?")
        params.append(f["dto"])
    if f.get("jst"):
        where.append("rating_verdict=?")
        params.append(f["jst"])
    if f.get("aist"):
        where.append("ai_signal=?")
        params.append(f["aist"])
    if f.get("arc") == "unarchived":
        where.append("archived=0")
    elif f.get("arc") == "archived":
        where.append("archived=1")
    if f.get("trd") == "trained":
        where.append("trained=1")
    elif f.get("trd") == "untrained":
        where.append("trained=0")
    if f.get("dataset") or f.get("ds"):
        where.append("dataset=?")
        params.append(f.get("dataset") or f.get("ds"))
    if f.get("q"):
        like = "%" + f["q"].lower() + "%"
        where.append("(lower(file) LIKE ? OR lower(top_character) LIKE ? OR lower(general_tags) LIKE ? "
                     "OR lower(copyright_tags) LIKE ? OR lower(reasons) LIKE ? OR lower(human_note) LIKE ? "
                     "OR lower(archive_group) LIKE ? OR lower(COALESCE(status,'')) LIKE ? "
                     "OR lower(COALESCE(human_status,'')) LIKE ? "
                     "OR lower(COALESCE(NULLIF(human_rating,''),rating,'')) LIKE ?)")
        params += [like] * 10
    sql = "SELECT * FROM images"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CASE WHEN COALESCE(human_status,'')='' THEN 0 ELSE 1 END, updated_at DESC, id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(int(limit))
    return {"cols": CSV_COLS, "rows": [row_to_dict(r) for r in conn.execute(sql, params).fetchall()]}


def set_state(conn, ids, fields, batch_id="", source="ui"):
    """Apply human state changes to selected image ids and record history."""
    allowed = ("human_status", "human_rating", "human_note")
    ts = now()
    batch_id = batch_id or ("S" + uuid.uuid4().hex)
    for iid in ids:
        cur = conn.execute("SELECT * FROM images WHERE id=?", (iid,)).fetchone()
        if cur is None:
            continue
        for k, v in fields.items():
            if k not in allowed or cur[k] == v:
                continue
            conn.execute("UPDATE images SET %s=?,updated_at=? WHERE id=?" % k, (v, ts, iid))
            conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                         (iid, k, cur[k], v, batch_id, ts, source))
    conn.commit()
    return batch_id


def undo_state_batch(conn, batch_id):
    """Undo only a human-state batch; never reinterpret file/training history."""
    allowed = ("human_status", "human_rating", "human_note")
    if not batch_id:
        raise ValueError("state batch is required")
    entries = conn.execute("SELECT * FROM state_history WHERE batch_id=? ORDER BY id DESC", (batch_id,)).fetchall()
    if not entries:
        raise ValueError("state batch not found")
    if any(e["source"] != "ui" or e["field"] not in allowed for e in entries):
        raise ValueError("batch is not a human-state update")
    ts = now()
    with conn:
        for e in entries:
            cur = conn.execute("SELECT * FROM images WHERE id=?", (e["image_id"],)).fetchone()
            if cur is None or cur[e["field"]] != e["new_value"]:
                raise ValueError("image state changed after this batch; undo aborted")
            conn.execute("UPDATE images SET %s=?,updated_at=? WHERE id=?" % e["field"],
                         (e["old_value"], ts, e["image_id"]))
        conn.execute("DELETE FROM state_history WHERE batch_id=? AND source='ui'", (batch_id,))
    return len(entries)


def archive_group_from_path(path, archive_root):
    """Keep the established <time>/<character>/<group...>/<file> convention."""
    parts = Path(path).resolve().relative_to(Path(archive_root).resolve()).parts
    group = parts[2:-1] if len(parts) >= 4 else parts[:-1]
    return "/".join(group)


def archive_commit(conn, batch_id, moves, archive_root=None):
    """Record verified archive moves and their image paths in one transaction."""
    ts = now()
    done = []
    with conn:
        prepared = []
        for m in moves:
            src, dst = m["from"], m["to"]
            cur = conn.execute("SELECT * FROM images WHERE file=?", (src,)).fetchone()
            if cur is None:
                raise ValueError("image is not registered in SQLite: %s" % src)
            conflict = conn.execute("SELECT id FROM images WHERE file=? AND id!=?",
                                    (dst, cur["id"])).fetchone()
            if conflict is not None:
                raise ValueError("destination belongs to another image: %s" % dst)
            group = m.get("archive_group")
            if group is None and archive_root is not None:
                group = archive_group_from_path(dst, archive_root)
            if group is None:
                parts = Path(m.get("dest", "")).parts
                group = "/".join(parts[2:-1] if len(parts) >= 4 else parts[:-1])
            prepared.append((m, cur, group))
        for m, cur, group in prepared:
            src, dst = m["from"], m["to"]
            orig = cur["original_file"] or src
            conn.execute("UPDATE images SET file=?,original_file=?,archived=1,archive_group=?,updated_at=? WHERE id=?",
                         (dst, orig, group, ts, cur["id"]))
            conn.execute("INSERT INTO archive_moves(batch_id,from_path,to_path,dest,ts) VALUES(?,?,?,?,?)",
                         (batch_id, src, dst, m.get("dest", ""), m.get("ts", ts)))
            conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                         (cur["id"], "file", src, dst, batch_id, ts, "archive"))
            done.append({"from": src, "to": dst})
    return done


def undo_archive_batch(conn, batch_id, moves=None):
    """Undo only moves that were actually restored on disk; retain other records."""
    entries = conn.execute("SELECT * FROM archive_moves WHERE batch_id=? ORDER BY id DESC", (batch_id,)).fetchall()
    if moves is not None:
        keys = {(m["from"], m["to"]) for m in moves}
        entries = [e for e in entries if (e["from_path"], e["to_path"]) in keys]
    ts = now()
    restored = []
    with conn:
        for e in entries:
            cur = conn.execute("SELECT * FROM images WHERE file=?", (e["to_path"],)).fetchone()
            if cur is None:
                continue
            conn.execute("UPDATE images SET file=?,archived=0,archive_group='',updated_at=? WHERE id=?",
                         (e["from_path"], ts, cur["id"]))
            conn.execute("INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                         (cur["id"], "file", e["to_path"], e["from_path"], batch_id, ts, "archive_undo"))
            conn.execute("DELETE FROM archive_moves WHERE id=?", (e["id"],))
            restored.append({"from": e["to_path"], "to": e["from_path"]})
    return restored


def export_csv(conn, path, rows=None, filters=None):
    if rows is None:
        rows = query_images(conn, filters)["rows"]
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return str(p)


def log_audit(conn, action, detail="", row_count=0):
    """Append one audit entry; also keeps every state change visible in one place."""
    conn.execute("INSERT INTO audit_log(ts,action,detail,row_count) VALUES(?,?,?,?)",
                 (now(), str(action), str(detail or ""), int(row_count or 0)))
    conn.commit()


def recent_audit(conn, limit=200):
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def add_export_record(conn, filename, scope="", filters=None, row_count=0):
    conn.execute("INSERT INTO export_history(ts,filename,scope,filters,row_count) VALUES(?,?,?,?,?)",
                 (now(), str(filename), str(scope or ""), json.dumps(filters or {}, ensure_ascii=False),
                  int(row_count or 0)))
    conn.commit()


def list_export_history(conn, limit=200):
    rows = conn.execute("SELECT * FROM export_history ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def delete_export_record(conn, rec_id):
    cur = conn.execute("DELETE FROM export_history WHERE id=?", (int(rec_id),))
    conn.commit()
    return cur.rowcount


def three_library(conn, rows=None):
    """Build style / character / pose anchor summaries from tags.

    rows: optional image rows (e.g. from query_images) restricting the scope.
    None means the entire library.
    """
    if rows is not None:
        ids = [int(r["id"]) for r in rows]
        if not ids:
            return {"character": [], "style": [], "pose": []}
        id_json = json.dumps(ids)
        img_scope = " AND id IN (SELECT value FROM json_each(?))"
        tag_scope = " AND image_id IN (SELECT value FROM json_each(?))"
        params = (id_json,)
    else:
        img_scope, tag_scope, params = "", "", ()
    char = conn.execute(
        "SELECT top_character AS name, COUNT(*) AS n, ROUND(AVG(char_score),3) AS avg_score "
        "FROM images WHERE top_character!=''" + img_scope + " GROUP BY top_character ORDER BY n DESC LIMIT 200",
        params).fetchall()
    style = conn.execute(
        "SELECT tag AS name, COUNT(*) AS n FROM image_tags WHERE category IN ('style','copyright')" + tag_scope +
        " GROUP BY tag ORDER BY n DESC LIMIT 200", params).fetchall()
    pose_sql = """
        SELECT tag AS name, COUNT(*) AS n FROM image_tags
        WHERE category='general' AND (
          tag LIKE '%posing%' OR tag LIKE '%pose%' OR tag LIKE '%lying%' OR tag LIKE '%sitting%'
          OR tag LIKE '%standing%' OR tag LIKE '%kneeling%' OR tag LIKE '%squatting%'
          OR tag LIKE '%looking_at_viewer%' OR tag LIKE '%from_above%' OR tag LIKE '%from_below%'
          OR tag LIKE '%cowboy_shot%' OR tag LIKE '%close-up%' OR tag LIKE '%full_body%'
          OR tag LIKE '%upper_body%' OR tag LIKE '%back%' OR tag LIKE '%leaning%'
          OR tag LIKE '%spread_legs%' OR tag LIKE '%on_side%' OR tag LIKE '%upside_down%')""" + tag_scope + """
        GROUP BY tag ORDER BY n DESC LIMIT 200"""
    pose = conn.execute(pose_sql, params).fetchall()
    return {
        "character": [dict(r) for r in char],
        "style": [dict(r) for r in style],
        "pose": [dict(r) for r in pose],
    }


def export_three_library(conn, out_dir, rows=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    lib = three_library(conn, rows=rows)
    paths = {}
    for name, rows in lib.items():
        p = out / ("index_%s.csv" % name)
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["name", "count", "avg_score"] if name == "character" else ["name", "count"])
            for r in rows:
                if name == "character":
                    w.writerow([r["name"], r["n"], r["avg_score"]])
                else:
                    w.writerow([r["name"], r["n"]])
        paths[name] = str(p)
    return paths


def main():
    ap = argparse.ArgumentParser(description="Initialize and migrate the SQLite image database")
    ap.add_argument("--db", default=str(DB_PATH))
    ap.add_argument("--data-dir", default=str(BASE / "data"))
    ap.add_argument("--no-migrate", action="store_true")
    ap.add_argument("--export-index", action="store_true")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = ap.parse_args()
    conn = connect(args.db)
    if not args.no_migrate:
        st = migrate(conn, args.data_dir)
        print(("迁移完成：{images} 张（CSV {csv_rows} 行、日志 {log_entries} 条、回填 {backfilled} 条）"
               if args.lang == "zh" else
               "Migrated {images} images (CSV {csv_rows} rows, log {log_entries}, backfill {backfilled})").format(**st))
    if args.export_index:
        print(json.dumps(export_three_library(conn, Path(args.data_dir) / "index"), ensure_ascii=False, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
