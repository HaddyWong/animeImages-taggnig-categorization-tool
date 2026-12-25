#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Move archived images that still need manual tagging back to data/raw.

By default this is a DRY RUN: it only prints what would be moved.
Pass --apply to actually move files and update SQLite / archive log / CSV.
Image files are moved (not deleted); already-accepted images stay archived.
"""
import argparse
import csv
import json
import os
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import tagger_db  # noqa: E402

MSG = {
    "zh": {
        "dry": "预览模式（未改动任何文件/数据库），加 --apply 执行",
        "apply": "执行模式：移动图片并同步数据库",
        "scope": "筛选口径",
        "selected": "选中 {n} 张",
        "would_move": "将移动：{src} -> {dst}",
        "moved": "已移动：{src} -> {dst}",
        "move_failed": "移动失败：{src} -> {dst}：{err}",
        "no_match": "没有符合条件的图片",
        "collision": "raw 中已存在同名文件，自动改名：{dst}",
        "summary": "完成：移动 {moved} 张 · 保留归档 {archived} 张 · 未归档 {unarchived} 张 · 待人工复核 {pending} 张 · 路径失效 {missing} 张",
        "csv": "已同步归档 CSV：{path}",
        "log": "已同步归档日志：{path}",
        "next": "下一步：把新图放入 data\\raw 后运行 一键打标.bat，或在复核台人工复核",
    },
    "en": {
        "dry": "DRY RUN (no files or DB changed); pass --apply to execute",
        "apply": "APPLY mode: moving files and syncing database",
        "scope": "Selection scope",
        "selected": "Selected {n} images",
        "would_move": "Would move: {src} -> {dst}",
        "moved": "Moved: {src} -> {dst}",
        "move_failed": "Move failed: {src} -> {dst}: {err}",
        "no_match": "No matching images",
        "collision": "Name already exists in raw, renamed to: {dst}",
        "summary": "Done: moved {moved} · still archived {archived} · unarchived {unarchived} · pending human review {pending} · broken paths {missing}",
        "csv": "Synced archive CSV: {path}",
        "log": "Synced archive log: {path}",
        "next": "Next: put new images in data\\raw and run tag_images.bat, or review manually in the workbench",
    },
}


def norm(p):
    return str(Path(str(p)).resolve()) if str(p) else ""


def unique_dest(raw_dir, src):
    dst = Path(raw_dir) / src.name
    if not dst.exists():
        return dst, False
    stem, suffix = dst.stem, dst.suffix
    i = 1
    while dst.exists():
        dst = Path(raw_dir) / ("%s_%d%s" % (stem, i, suffix))
        i += 1
    return dst, True


def select_rows(conn, scope):
    out = []
    for r in conn.execute("SELECT * FROM images WHERE archived=1 ORDER BY id").fetchall():
        missing = not Path(r["file"]).is_file()
        review = (r["status"] or "") == "review"
        unreviewed = not (r["human_status"] or "")
        if scope == "all":
            hit = True
        elif scope == "broken":
            hit = missing or unreviewed
        else:  # review
            hit = missing or unreviewed or review
        if hit:
            out.append(r)
    return out


def sync_archive_log(log_path, moved_from):
    if not Path(log_path).exists():
        return 0
    targets = set(moved_from)
    targets |= {norm(x) for x in moved_from}
    kept = []
    removed = 0
    for line in Path(log_path).read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except Exception:
            kept.append(line)
            continue
        to = e.get("to", "")
        if to in targets or norm(to) in targets:
            removed += 1
        else:
            kept.append(line)
    tmp = str(log_path) + ".tmp"
    Path(tmp).write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    os.replace(tmp, log_path)
    return removed


def main():
    ap = argparse.ArgumentParser(description="Move pending archived images back to data/raw")
    ap.add_argument("--apply", action="store_true", help="Actually move files and update DB")
    ap.add_argument("--scope", choices=("review", "broken", "all"), default="review")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    ap.add_argument("--db", default=str(BASE / "data" / "tagger.db"))
    ap.add_argument("--data-dir", default=str(BASE / "data"))
    args = ap.parse_args()
    t = MSG[args.lang]

    data = Path(args.data_dir)
    raw_dir = data / "raw"
    log_path = data / "archived" / "_archive_log.jsonl"
    csv_path = data / "tagged" / "all_archived.csv"
    conn = tagger_db.connect(args.db)

    rows = select_rows(conn, args.scope)
    print(t["apply"] if args.apply else t["dry"])
    print("%s: %s | %s" % (t["scope"], args.scope, t["selected"].format(n=len(rows))))
    if not rows:
        print(t["no_match"])

    plan = []
    for r in rows:
        src = Path(r["file"])
        dst, collided = unique_dest(raw_dir, src)
        if collided:
            print(t["collision"].format(dst=dst))
        plan.append((r, src, dst))
        print((t["moved"] if args.apply else t["would_move"]).format(src=src, dst=dst))

    if not args.apply:
        return 0

    raw_dir.mkdir(parents=True, exist_ok=True)
    moved = 0
    moved_from = []
    for r, src, dst in plan:
        if not src.is_file():
            print(t["move_failed"].format(src=src, dst=dst, err="source missing"))
            continue
        try:
            shutil.move(str(src), str(dst))
        except Exception as e:
            print(t["move_failed"].format(src=src, dst=dst, err=e))
            continue
        moved_from.append(str(src))
        ts = tagger_db.now()
        conn.execute(
            "UPDATE images SET file=?,original_file=?,archived=0,human_status='',archive_group='',updated_at=? WHERE id=?",
            (str(dst), str(dst), ts, r["id"]))
        if (r["human_status"] or ""):
            conn.execute(
                "INSERT INTO state_history(image_id,field,old_value,new_value,batch_id,ts,source) VALUES(?,?,?,?,?,?,?)",
                (r["id"], "human_status", r["human_status"], "", "R" + str(int(ts.replace("-", "").replace(" ", "").replace(":", "").replace(".", ""))), ts, "rollback_to_raw"))
        conn.execute("DELETE FROM archive_moves WHERE to_path=? OR to_path=?",
                     (str(src), norm(src)))
        moved += 1
    conn.commit()

    removed = sync_archive_log(log_path, moved_from)
    print(t["log"].format(path=log_path) + " (-%d)" % removed)

    remaining = [dict(x) for x in conn.execute("SELECT * FROM images WHERE archived=1 ORDER BY id").fetchall()]
    tagger_db.export_csv(conn, csv_path, rows=remaining)
    print(t["csv"].format(path=csv_path))

    archived = conn.execute("SELECT COUNT(*) FROM images WHERE archived=1").fetchone()[0]
    unarchived = conn.execute("SELECT COUNT(*) FROM images WHERE archived=0").fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM images WHERE archived=0 AND human_status=''").fetchone()[0]
    missing = sum(1 for x in conn.execute("SELECT file FROM images").fetchall() if not Path(x["file"]).is_file())
    print(t["summary"].format(moved=moved, archived=archived, unarchived=unarchived,
                              pending=pending, missing=missing))
    print(t["next"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
