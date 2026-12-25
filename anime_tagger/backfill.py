"""Backfill human review fields into a freshly tagged CSV from the archive layout.

Archive folder convention:
    data/archived/<time>/<character>/<group>[/<ai_group>]/<filename>
where <group> is one of 通过 / 待定 / 剔除 (pass / review / reject).

Existing human_rating / human_note from older CSVs are preserved by matching
archived paths through _archive_log.jsonl. Idempotent: safe to re-run.
"""
import argparse
import csv
import json
import shutil
from pathlib import Path

from .constants import PROJECT_ROOT

BASE = PROJECT_ROOT
DATA = BASE / "data"
ARCHIVE_DIR = DATA / "archived"
TAGGED_DIR = DATA / "tagged"
REVIEW_DIR = DATA / "review"
LOG = ARCHIVE_DIR / "_archive_log.jsonl"

GROUP_MAP = {"通过": "pass", "待定": "review", "剔除": "reject",
             "pass": "pass", "review": "review", "reject": "reject"}
MSG = {
    "zh": {
        "missing": "目标 CSV 不存在：{p}",
        "done": "回填完成：{n} 条，人工状态 {s} 条，人工分级 {r} 条，归档分组 {g} 条",
        "backup": "已备份原文件：{p}",
    },
    "en": {
        "missing": "Target CSV not found: {p}",
        "done": "Backfilled {n} rows: human_status {s}, human_rating {r}, archive_group {g}",
        "backup": "Backed up original: {p}",
    },
}


def archive_log_map():
    if not LOG.exists():
        return {}
    out = {}
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
            if e.get("from") and e.get("to"):
                out[str(Path(e["from"]).resolve())] = str(Path(e["to"]).resolve())
        except Exception:
            pass
    return out


def legacy_human_fields(target, fmap):
    """Collect non-empty human_rating / human_note from all other CSVs."""
    out = {}
    for p in sorted(TAGGED_DIR.glob("*.csv")):
        if p.resolve() == target.resolve():
            continue
        try:
            with p.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    raw = row.get("file", "")
                    key = fmap.get(str(Path(raw).resolve()), str(Path(raw).resolve()))
                    cur = out.setdefault(key, {})
                    for field in ("human_rating", "human_note"):
                        val = (row.get(field) or "").strip()
                        if val:
                            cur[field] = val
        except Exception:
            continue
    return out


def main():
    global DATA, ARCHIVE_DIR, TAGGED_DIR, REVIEW_DIR, LOG
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(DATA))
    ap.add_argument("--csv", default="")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = ap.parse_args()
    m = MSG[args.lang]
    DATA = Path(args.data_dir)
    ARCHIVE_DIR, TAGGED_DIR, REVIEW_DIR = DATA / "archived", DATA / "tagged", DATA / "review"
    LOG = ARCHIVE_DIR / "_archive_log.jsonl"
    target = Path(args.csv) if args.csv else TAGGED_DIR / "all_archived.csv"
    if not target.is_file():
        raise SystemExit(m["missing"].format(p=target))

    fmap = archive_log_map()
    legacy = legacy_human_fields(target, fmap)
    with target.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        cols = list(rd.fieldnames or [])
        rows = list(rd)
    for field in ("human_status", "human_note", "human_rating", "archive_group"):
        if field not in cols:
            cols.append(field)

    arch_root = ARCHIVE_DIR.resolve()
    n_status = n_rating = n_group = 0
    for row in rows:
        fp = Path(row.get("file", "")).resolve()
        try:
            parts = fp.relative_to(arch_root).parts
        except ValueError:
            continue
        if len(parts) < 4:
            continue
        group = parts[2]
        row["human_status"] = GROUP_MAP.get(group, row.get("human_status", ""))
        row["archive_group"] = "/".join(parts[2:-1])
        if row["human_status"]:
            n_status += 1
        if row["archive_group"]:
            n_group += 1
        old = legacy.get(str(fp), {})
        if old.get("human_rating") and not row.get("human_rating"):
            row["human_rating"] = old["human_rating"]
        if old.get("human_note") and not row.get("human_note"):
            row["human_note"] = old["human_note"]
        if row.get("human_rating"):
            n_rating += 1

    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    backup = REVIEW_DIR / (target.stem + "_pre_backfill.csv")
    if not backup.exists():
        shutil.copy2(target, backup)
        print(m["backup"].format(p=backup), flush=True)

    with target.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(m["done"].format(n=len(rows), s=n_status, r=n_rating, g=n_group), flush=True)


if __name__ == "__main__":
    main()
