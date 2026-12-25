"""Anime tagger + confidence-based dataset filter (Phase A).

Uses pixai-labs/pixai-tagger-v1.0 with the bundled portable Python.
Balanced profile: high-confidence -> auto_accept, uncertain -> review,
non-anime / empty -> reject. Thresholds live in tagger_thresholds.json so they can
be tuned without re-running the model if raw scores are exported.
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageOps

from .constants import IMAGE_EXTS, PROJECT_ROOT

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

DEFAULT_THRESHOLDS = {
    "general": 0.35,
    "character": 0.75,
    "style": 0.30,
    "copyright": 0.50,
    "meta": 0.20,
    "rating": 0.41,
    "character_recall": 0.27,
    "min_general_tags": 5,
    "runner_up_margin": 0.10,
}


def load_tagger(model_path: str, device: str = "cpu"):
    from transformers import pipeline
    return pipeline(
        model=model_path,
        image_processor=model_path,
        trust_remote_code=True,
        device=device,
    )


def pipeline_threshold(pipe, min_score: float):
    """Keep existing min_score for tag categories, but fetch full meta head (145 tags)."""
    cats = [cat for cat, _ in pipe.model.config.tags_split]
    return {cat: (0.001 if cat == "meta" else min_score) for cat in cats}


def ai_signal(meta: dict):
    g = float(meta.get("ai-generated", 0.0))
    a = float(meta.get("ai-assisted", 0.0))
    if g >= 0.80:
        return "high_ai"
    if g >= 0.50:
        return "likely_ai"
    if a >= 0.50 or (a >= 0.25 and g >= 0.20):
        return "ai_assisted"
    return "none"


def extract_categories(raw):
    """Normalize pipeline output into {category: {tag: score}}."""
    if isinstance(raw, dict):
        if "results" in raw and isinstance(raw["results"], dict):
            return raw["results"]
        if all(isinstance(v, dict) for v in raw.values()):
            return raw
    if isinstance(raw, list):
        out = {}
        for item in raw:
            cat = item.get("category", item.get("group", "general"))
            out.setdefault(cat, {})[item["label"]] = float(item["score"])
        return out
    return {}


def top_n(scores: dict, n: int = 8):
    return sorted(scores.items(), key=lambda kv: -kv[1])[:n]


def classify(cats: dict, th: dict):
    general = cats.get("general", {})
    character = cats.get("character", {})
    style = cats.get("style", {})
    copyright = cats.get("copyright", {})
    rating = cats.get("rating", {})
    meta = cats.get("meta", {})

    gen_hits = {k: v for k, v in general.items() if v >= th["general"]}
    char_hits = {k: v for k, v in character.items() if v >= th["character"]}
    char_recall = {k: v for k, v in character.items() if v >= th["character_recall"]}
    style_hits = {k: v for k, v in style.items() if v >= th["style"]}
    copy_hits = {k: v for k, v in copyright.items() if v >= th["copyright"]}
    rate_hits = {k: v for k, v in rating.items() if v >= th["rating"]}

    char_top = top_n(character, 2)
    c1 = char_top[0] if len(char_top) > 0 else ("", 0.0)
    c2 = char_top[1] if len(char_top) > 1 else ("", 0.0)
    style_top = top_n(style, 1)[0] if style else ("", 0.0)
    rate_top = top_n(rating, 1)[0] if rating else ("", 0.0)

    reasons = []
    if len(gen_hits) < th["min_general_tags"]:
        reasons.append("few_general_tags")
    if not char_hits:
        reasons.append("no_high_conf_character")
    if c1[1] >= th["character_recall"] and (c1[1] - c2[1]) < th["runner_up_margin"]:
        reasons.append("ambiguous_character")
    # style / copyright heads are sparse on many illustrations; record but do not gate on them
    if not rate_hits:
        reasons.append("no_rating_consensus")

    if len(gen_hits) < 2 and not char_hits:
        status = "reject"
    elif reasons:
        status = "review"
    else:
        status = "auto_accept"

    return {
        "status": status,
        "reasons": ";".join(reasons),
        "top_character": c1[0],
        "char_score": round(c1[1], 4),
        "runner_up_character": c2[0],
        "runner_up_score": round(c2[1], 4),
        "top_style": style_top[0],
        "style_score": round(style_top[1], 4),
        "rating": rate_top[0],
        "rating_score": round(rate_top[1], 4),
        "general_tag_count": len(gen_hits),
        "general_tags": "|".join(k for k, _ in top_n(gen_hits, 32)),
        "style_tags": "|".join(k for k, _ in top_n(style_hits, 12)),
        "copyright_tags": "|".join(k for k, _ in top_n(copy_hits, 8)),
        "character_candidates": "|".join(f"{k}:{v:.3f}" for k, v in top_n(char_recall, 5)),
        "ai_generated_score": round(float(meta.get("ai-generated", 0.0)), 4),
        "ai_assisted_score": round(float(meta.get("ai-assisted", 0.0)), 4),
        "official_art_score": round(float(meta.get("official_art", 0.0)), 4),
        "photo_medium_score": round(float(meta.get("photo_(medium)", 0.0)), 4),
        "ai_signal": ai_signal(meta),
        "raw_scores": json.dumps(
            {cat: dict(top_n(vals, 24)) for cat, vals in cats.items()},
            ensure_ascii=False,
        ),
    }


MSG = {
    "zh": {
        "no_images": "未找到图片",
        "start": "启动：{device} 模式，共 {n} 张",
        "done": "完成",
        "csv": "CSV",
        "review": "复核清单",
    },
    "en": {
        "no_images": "No images found",
        "start": "Starting: {device} mode, {n} images",
        "done": "DONE",
        "csv": "CSV",
        "review": "Review list",
    },
}


def ensure_dirs(base: Path):
    """Create the full portable folder skeleton if missing (fresh clone / slim package)."""
    for rel in (
        "data/raw", "data/tagged", "data/review", "data/thumbs",
        "data/archived", "models/pixai-tagger-v1.0",
    ):
        (base / rel).mkdir(parents=True, exist_ok=True)


def main():
    ensure_dirs(PROJECT_ROOT)
    ap = argparse.ArgumentParser()
    base = PROJECT_ROOT
    default_out = base / "data" / "tagged" / ("auto_" + time.strftime("%Y%m%d_%H%M%S") + ".csv")
    ap.add_argument("--input", default=str(base / "data" / "raw"))
    ap.add_argument("--out", default=str(default_out))
    ap.add_argument("--review", default="")
    ap.add_argument("--model", default=str(base / "models" / "pixai-tagger-v1.0"))
    ap.add_argument("--thresholds", default=str(base / "tagger_thresholds.json"))
    ap.add_argument("--device", default="cpu", help="cpu or cuda (ROCm maps to cuda)")
    ap.add_argument("--min-score", type=float, default=0.05, help="raw score floor fetched from tagger")
    ap.add_argument("--inspect", action="store_true", help="print raw structure for first image only")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--lang", choices=("zh", "en"), default="zh", help="console output language")
    args = ap.parse_args()
    M = MSG[args.lang]

    th = dict(DEFAULT_THRESHOLDS)
    if args.thresholds and Path(args.thresholds).exists():
        th.update(json.loads(Path(args.thresholds).read_text(encoding="utf-8")))

    files = sorted(
        p for p in Path(args.input).rglob("*")
        if p.suffix.lower() in IMAGE_EXTS
    )
    if args.limit:
        files = files[: args.limit]
    if not files:
        print(M["no_images"], file=sys.stderr)
        return 1

    print(M["start"].format(device=args.device, n=len(files)), flush=True)
    tagger = load_tagger(args.model, args.device)
    if args.inspect:
        with Image.open(files[0]) as im:
            img = ImageOps.exif_transpose(im).convert("RGB")
        raw = tagger(img, threshold=pipeline_threshold(tagger, args.min_score))
        cats = extract_categories(raw)
        print(json.dumps({k: len(v) for k, v in cats.items()}, ensure_ascii=False))
        for k, v in cats.items():
            print(k, top_n(v, 8))
        return 0
    out_path = Path(args.out)
    review_path = Path(args.review) if args.review else out_path.with_name("review_" + out_path.name)
    if out_path.resolve() == review_path.resolve():
        raise ValueError("--review must be different from --out")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name(".%s.%d.part" % (out_path.name, os.getpid()))
    tmp_review = review_path.with_name(".%s.%d.part" % (review_path.name, os.getpid()))

    fields = [
        "file", "status", "reasons", "top_character", "char_score",
        "runner_up_character", "runner_up_score", "top_style", "style_score",
        "rating", "rating_score", "general_tag_count", "general_tags",
        "style_tags", "copyright_tags", "character_candidates",
        "ai_generated_score", "ai_assisted_score", "official_art_score",
        "photo_medium_score", "ai_signal", "raw_scores",
    ]
    counts = {"auto_accept": 0, "review": 0, "reject": 0}

    try:
        with tmp_out.open("w", newline="", encoding="utf-8-sig") as fout, \
             tmp_review.open("w", newline="", encoding="utf-8-sig") as frev:
            writer = csv.DictWriter(fout, fieldnames=fields)
            rev_writer = csv.DictWriter(frev, fieldnames=fields)
            writer.writeheader()
            rev_writer.writeheader()

            for i, path in enumerate(files, 1):
                try:
                    with Image.open(path) as im:
                        img = ImageOps.exif_transpose(im).convert("RGB")
                except Exception as exc:
                    row = {"file": str(path), "status": "reject",
                           "reasons": "corrupt_or_unreadable: " + str(exc)}
                else:
                    try:
                        raw = tagger(img, threshold=pipeline_threshold(tagger, args.min_score))
                        cats = extract_categories(raw)
                        row = {"file": str(path), **classify(cats, th)}
                    except Exception as exc:
                        raise RuntimeError("tagger inference failed for %s: %s" % (path, exc)) from exc
                counts[row["status"]] = counts.get(row["status"], 0) + 1
                writer.writerow(row)
                if row["status"] in ("review", "error"):
                    rev_writer.writerow(row)
                if i % 10 == 0 or i == len(files):
                    print(f"[{i}/{len(files)}] {counts}", flush=True)

        os.replace(tmp_review, review_path)
        os.replace(tmp_out, out_path)
    except BaseException:
        for partial in (tmp_out, tmp_review):
            try:
                partial.unlink()
            except OSError:
                pass
        raise

    print(M["done"], counts)
    print(M["csv"] + ":", out_path)
    print(M["review"] + ":", review_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
