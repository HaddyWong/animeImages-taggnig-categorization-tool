# ComfyUI Tagger Portable Toolkit

An all-in-one portable toolkit for **batch tagging → confidence-based filtering → human review → rating/AI-aware archiving** of anime / 2D game character reference images.

It runs completely independently of ComfyUI and never modifies any existing ComfyUI installation. The whole folder can be copied to any Windows x64 machine and used by double-clicking a `.bat` file. The tagging model is `pixai-labs/pixai-tagger-v1.0`, which outputs 30,877 Danbooru-style tags with per-tag confidence scores across six categories (general / character / style / copyright / meta / rating). Its purpose is to prepare a clean character, style and rating reference library for a downstream **"LLM generates structured prompts → ComfyUI batch generation"** pipeline.

> 中文文档见 [README_CN.md](README_CN.md) · Repository: https://github.com/HaddyWong/animeImages-taggnig-categorization-tool.git

---

## 1. Directory Layout

```text
animeImages-taggnig-categorization-tool\
├── 启动复核台.bat          Double-click: launch the Web review workbench (Chinese UI, auto-installs deps)
├── start_review.bat       Double-click: launch the Web review workbench (English UI, auto-installs deps)
├── 一键打标.bat            Double-click: tag data\raw and export CSV (Chinese console, accepts a dragged folder)
├── tag_images.bat         Double-click: tag data\raw and export CSV (English console, accepts a dragged folder)
├── 安装依赖.bat            Double-click: install Python + dependencies from official sources (Chinese output)
├── install_deps.bat       Double-click: install Python + dependencies from official sources (English output)
├── 下载模型权重.bat        Double-click: download PixAI Tagger model weights (Chinese output)
├── download_models.bat    Double-click: download PixAI Tagger model weights (English output)
├── README.md / README_CN.md   English / Chinese documentation
├── gpu_python.txt.example Template for manual GPU Python path (copy to gpu_python.txt)
├── .gitignore             Keeps Python runtime, model weights and image data out of git
├── requirements.txt       Official PyPI dependencies (pinned versions)
├── requirements_torch.txt PyTorch official CPU-index dependencies
├── 回退待复核到raw.bat / rollback_to_raw.bat   Double-click rollback wrapper (Chinese / English)
├── anime_tagger\           Python package containing the implementation
│   ├── review_web.py      Local review workbench (stdlib HTTP server + single-page frontend)
│   ├── db.py               SQLite schema, migration, state history and 3-library index
│   ├── tagger.py           Tagging and confidence-filtering implementation
│   ├── backfill.py         Restore human review fields from archive folders
│   ├── rollback.py         Move pending/broken archived images back to raw
│   ├── downloads.py        Model download implementation
│   └── constants.py        Shared project paths and image extensions
├── review_gui.py / tagger_db.py / tagger_filter.py / backfill_from_archive.py / rollback_to_raw.py / download_models.py
│                          Thin compatibility launchers; existing commands keep working
├── tests\                  Regression tests using temporary databases and folders only
├── tagger_thresholds.json Balanced-profile thresholds, editable without re-running the model
├── gpu_python.txt         Optional: manual path(s) to a Python with GPU-enabled torch
├── python\                Embedded Python 3.12.10 + site-packages (may be removed for distribution)
├── models\pixai-tagger-v1.0\  Model weights (~1.9 GB)
└── data\
    ├── raw\               Put untagged source images here
    ├── tagged\            Tagging CSVs and human-reviewed exported CSVs
    ├── review\            Low-confidence review lists and CSV backups
    ├── index\             Exported 3-library index CSVs (character / style / pose)
    ├── thumbs\            Auto-generated thumbnail cache
    ├── tagger.db          Local SQLite database (runtime data, excluded from git)
    └── archived\          Archived photos: <time> / <character> / <group> [ / <AI bucket> ]
```

> All script paths are resolved relative to their own location; there are no hardcoded drive letters. The entire folder is portable across Windows x64 machines.
>
> A fresh git clone already ships the folder skeleton (`.gitkeep` placeholders). Every `.bat` launcher and both Python scripts also create any missing `data\*` and `models\pixai-tagger-v1.0` directories automatically — no manual setup needed (you only need to supply the model weights and images).
>
> **Supported image formats**: `.jpg`, `.jpeg`, `.jfif`, `.png`, `.webp`, `.bmp`, `.tif`, `.tiff`, `.gif`, `.avif`, `.heic`, `.heif` (animated GIFs use the first frame only). HEIC/HEIF decoding is provided by `pillow-heif`, installed automatically with the other dependencies.

---

## 2. Quick Start

### 2.1 First run on a new Windows machine (easiest)

1. Copy the entire `animeImages-taggnig-categorization-tool` folder to the target Windows x64 machine.
2. Put images into `data\raw` (or drag any image folder onto the `一键打标.bat` icon).
3. **Double-click `一键打标.bat` / `启动复核台.bat` (Chinese) or `tag_images.bat` / `start_review.bat` (English)**.
   - Each script checks whether `python\python.exe` and all dependencies are present. If anything is missing, it automatically calls `安装依赖.bat` or `install_deps.bat` to download and install from official sources — no command line needed.
   - If downloads are slow or blocked, enable your proxy before double-clicking; `pip` automatically honors system proxy environment variables.
4. Once tagging finishes, the workbench automatically imports the new CSV into `data\tagger.db` and shows **all tagged images** by default — unreviewed first, then most recently updated. No CSV selection is needed; CSVs are only an import/export format.

### 2.2 Slimming the package for distribution (optional)

`python\Lib\site-packages` is roughly 2 GB. To reduce copy size, delete that directory in the distribution copy while **keeping `python\python.exe` and `python312._pth`**; the first double-click on the target machine restores dependencies automatically. You can even delete the whole `python\` folder — the installer will download the official Python 3.12.10 embeddable package from `python.org` and configure `_pth` for you.

We recommend shipping `models\pixai-tagger-v1.0` with the package (1.9 GB) so each machine does not need to re-download it. On a fresh clone / slim package, **double-click `下载模型权重.bat` (Chinese) or `download_models.bat` (English)** to pull `pixai-labs/pixai-tagger-v1.0` (~1.9 GB) from the official Hugging Face Hub into `models\pixai-tagger-v1.0\`. It auto-creates folders, installs `huggingface_hub` if needed, and skips downloading when all required files are already present.

Extra arguments are passed through to `download_models.py`:

| Usage | Command |
|---|---|
| Mirror (if Hugging Face is slow/blocked) | `下载模型权重.bat --mirror` / `download_models.bat --mirror` |
| Re-check / re-download | `下载模型权重.bat --force` / `download_models.bat --force` |
| Advanced: manual CLI | `python\python.exe download_models.py --lang en --mirror` |

The mirror uses `https://hf-mirror.com`; you can also set `HF_ENDPOINT` yourself. Enable your proxy before running if downloads are blocked.

### 2.3 Manual dependency installation

Double-click `安装依赖.bat` (Chinese) or `install_deps.bat` (English). It is idempotent — already satisfied packages are skipped.

| Step | Official source |
|---|---|
| 1. Embedded Python 3.12.10 (if missing) | `https://www.python.org/ftp/python/3.12.10/` |
| 2. Write `python312._pth` (with `Lib\site-packages`, `import site`) | local config |
| 3. Bootstrap pip (if missing) | `https://bootstrap.pypa.io/get-pip.py` |
| 4. CPU-only torch / torchvision | `https://download.pytorch.org/whl/cpu` |
| 5. Remaining dependencies | `https://pypi.org/simple` |
| 6. Import self-check | prints torch / transformers / Pillow versions |

Pinned versions: `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`, `transformers==5.27.1`, `timm==1.0.32`, `Pillow==13.0.0`, `pillow-heif==1.9.0`, `numpy==2.5.5`, `huggingface_hub==2.8.0`, `safetensors==0.8.0`.

---

## 3. Double-Click Entrypoints (Chinese / English)

Every entrypoint has a Chinese and an English launcher; the language you launch with determines console messages, the initial Web UI language, and background tagging logs.

| Function | Chinese launcher | English launcher |
|---|---|---|
| Review workbench | `启动复核台.bat` | `start_review.bat` |
| Batch tagging | `一键打标.bat` | `tag_images.bat` |
| Dependency installer | `安装依赖.bat` | `install_deps.bat` |
| Model weights downloader | `下载模型权重.bat` | `download_models.bat` |

### `一键打标.bat` / `tag_images.bat`

- Tags all images under `data\raw` recursively by default; **drag any image folder onto the bat icon** to tag a specific folder instead.
- Uses the portable CPU-only torch: universal across AMD / NVIDIA, roughly 10 s per image.
- Passes `--lang zh` or `--lang en` to `tagger_filter.py` for localized console output.
- Writes `data\tagged\auto_YYYYMMDD_HHMMSS.csv` and `review_auto_YYYYMMDD_HHMMSS.csv`.
- Unreadable images become `reject` rows and processing continues. Model, GPU, or system failures abort the whole run with a non-zero exit code; temporary CSVs are removed and are not imported as successful results.
- To use GPU acceleration (typically several times faster than CPU), see Section 7.

### `启动复核台.bat` / `start_review.bat`

- Starts a local Web service at `http://127.0.0.1:8765` with `--lang zh` or `--lang en` as the initial UI language, and opens the browser automatically.
- If port 8765 is already in use, another instance is running — just refresh your browser; or pick another port:

```bash
python\python.exe review_gui.py --port 8766 --lang en
```

### `安装依赖.bat` / `install_deps.bat`

- Standalone environment repair / reinstall; called automatically with `/auto` by the launchers above (skips the trailing pause on success).

### `下载模型权重.bat` / `download_models.bat`

- Pulls `pixai-labs/pixai-tagger-v1.0` into `models\pixai-tagger-v1.0\` via `download_models.py`; idempotent (skips when already complete).
- Only needs `huggingface_hub` (installed automatically from official PyPI if missing); does not download the larger CPU torch just to fetch weights.
- Extra args such as `--mirror` and `--force` are forwarded (`下载模型权重.bat --mirror`).

---

## 4. Tagging Script `tagger_filter.py`

### CLI usage

```bash
python\python.exe tagger_filter.py \
  --input "data\raw" \
  --out "data\tagged\my_batch.csv" \
  --thresholds "tagger_thresholds.json" \
  --device cpu
```

| Flag | Description |
|---|---|
| `--input` | Image directory (recursive) |
| `--out` | Output CSV path; timestamped filename if omitted |
| `--review` | Review-list CSV path; defaults to `data\review\review_<out name>` |
| `--model` | Model path; defaults to `models/pixai-tagger-v1.0` |
| `--thresholds` | Threshold JSON; defaults to the bundled `tagger_thresholds.json` |
| `--device` | `cpu` (default) or `cuda` (both AMD ROCm and NVIDIA CUDA use `cuda`) |
| `--min-score` | Raw score floor for tags, default `0.05`; `meta` internally uses `0.001` to reliably capture AI-signal tags |
| `--limit N` | Process only the first N images (smoke test) |
| `--lang` | Console output language: `zh` (default) or `en` |
| `--inspect` | Print per-category tag counts for one image without writing CSV |

### Balanced-profile thresholds (`tagger_thresholds.json`)

PixAI v1.0's official defaults lean toward recall (e.g. `character` 0.27), so they need to be raised for data curation:

| Setting | Value | Effect |
|---|---:|---|
| `general` | 0.35 | At least `min_general_tags` (5) general tags above threshold |
| `character` | 0.75 | High-confidence named-character threshold |
| `character_recall` | 0.27 | Candidate-character recall threshold; top-2 gap < `runner_up_margin` (0.10) → `ambiguous_character` |
| `rating` | 0.41 | At least one rating class reaches consensus |
| `style` / `copyright` / `meta` | 0.30 / 0.50 / 0.20 | Recorded only, not hard gates (these heads are sparse on illustrations) |

Auto status (`status`):
- `auto_accept`: ≥5 general tags, named character ≥0.75, rating consensus ≥0.41, no character ambiguity
- `review`: missing one of the above, but not obviously invalid
- `reject`: <2 general tags and no high-confidence character (typically corrupt files, non-anime, or heavily cropped)

`reasons` lists the failed checks: `few_general_tags`, `no_high_conf_character`, `ambiguous_character`, `no_rating_consensus`.

### CSV columns

| Column | Meaning |
|---|---|
| `file` | Absolute image path |
| `status` / `reasons` | Auto decision and failed checks |
| `top_character` / `char_score` | Highest-confidence named character and score |
| `runner_up_character` / `runner_up_score` | Second-best character and score (ambiguity check) |
| `top_style` / `style_score` | Style tag and score |
| `rating` / `rating_score` | Effective Danbooru rating (`rating:s` / `rating:q` / `rating:e`) and model top-class score |
| `human_rating` | Manual rating override appended on review export; when set, `rating` reflects this value and is used for filtering and archiving |
| `general_tag_count` / `general_tags` | Count and `\|`-separated list of passing general tags |
| `style_tags` / `copyright_tags` / `character_candidates` | Style / IP / character candidate lists |
| `ai_generated_score` / `ai_assisted_score` / `official_art_score` / `photo_medium_score` | Weak AI-related meta-head scores |
| `ai_signal` | `high_ai` / `likely_ai` / `ai_assisted` / `none` |
| `raw_scores` | JSON of top scores per category |
| `human_status` / `human_note` | Appended on review CSV export |
| `original_file` | Appended after archiving, preserving the pre-archive path |

---

## 5. Human Review Workbench `review_gui.py`

### Language switching (i18n)

The workbench ships with a full Chinese/English dictionary (`I18N` in `anime_tagger/review_web.py`) covering every button, filter, card label, rating verdict, modal, alert and status hint. The initial language comes from `--lang zh|en` passed by the launcher; the **Language / 语言** dropdown in the header switches instantly at runtime and remembers your choice in `localStorage`. Background tagging logs also follow the active language. Archive folder names (`通过/待定/剔除`, `AI生成_高置信`, etc.) remain fixed so existing archives are never split by a UI language change.

### SQLite state management

`data\tagger.db` is the single source of truth for paths, auto tags, human decisions, change history and archive moves. It is **local runtime data and excluded from git** (`.gitignore` ignores `data/**` while keeping `.gitkeep` skeletons); schema and migration code lives in `anime_tagger/db.py`. Cross-machine sync is done by copying the `data\` folder or by CSV import/export.

- **Default view**: with no CSV selected and no filters applied, the workbench shows **every tagged image** sorted by unreviewed first, then `updated_at DESC`.
- **Three state layers**: auto layer (`status`, `rating`, AI signal, tags) refreshed on re-tagging; human layer (`human_status`, `human_rating`, `human_note`) always takes precedence and is never overwritten by re-tagging; lifecycle layer (`file`, `original_file`, `archived`, `archive_group`).
- **History & undo**: every human state change is recorded in `state_history` with a unique batch ID. Undo accepts only human-state (`source='ui'`) batches and refuses to overwrite a value changed later. Archive moves are journaled per item with database-failure compensation; a partial undo updates only files actually restored.
- **Migration**: on first start of an empty database, `tagger_db.migrate()` imports all `data\tagged\*.csv` and `data\archived\_archive_log.jsonl`, resolves old raw paths through the log, and backfills `human_status` from the archive folder layout (`通过/待定/剔除` → `pass/review/reject`). Command line: `python\python.exe tagger_db.py`.
- **CSV interchange**: "Select CSV", drag-and-drop CSV, or "Import server CSV" ingest rows into SQLite (existing human fields are preserved on conflict). "Export reviewed CSV" writes the current filter or all rows to `data\tagged\reviewed_<timestamp>.csv`.

### Code architecture and tests

Root `.py` files are thin compatibility launchers. Implementation lives in the `anime_tagger` package and regression tests in `tests`. Existing launcher commands remain unchanged. Run all tests with:

```bash
python\python.exe -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and image folders; they do not touch `data\tagger.db` or real image files.

### Filters (combinable)

| Filter | Options |
|---|---|
| Auto decision | All / Auto: pass / Auto: review / Auto: reject (filters `status`) |
| Human review | All / Unreviewed / Human: pass / Human: maybe / Human: reject (filters `human_status`) |
| Rating | All / `rating:s` (safe) / `rating:q` (questionable) / `rating:e` (explicit), localized in both languages; matches the **effective** rating including manual overrides |
| Rating sanity | All / OK / Caution / Borderline-conflict / No score |
| AI signal | All / High-confidence AI / Likely AI / Likely AI-assisted / None |
| Archive status | All / **Unarchived** / Archived (filters `archived`) |
| Keyword | Matches filename, character, tags, reasons, notes, archive group |

A typical review queue is **Auto: review + Human: Unreviewed + Unarchived**.

### Three-library index (Phase 4)

`image_tags` stores per-category tags with scores for fast SQL filtering and co-occurrence queries. Click **Export 3-library index** to write `data\index\index_character.csv`, `index_style.csv` and `index_pose.csv` (character / style+copyright / pose+composition anchors) for the downstream prompt-routing pipeline.

### Manual rating override (i18n)

Every card and the full-size modal include a **Manual rating** row with `s / q / e` buttons plus **Restore auto**. Clicking a rating sets `human_rating` and updates the effective `rating` (shown with a "Manual rating" tag on the card); the rating sanity verdict still displays the model's raw `s/q/e` probabilities for reference. The bulk toolbar on Tagging & export also offers a **Bulk set manual rating** dropdown + **Apply rating** button acting on that page's current filter. All rating labels, tooltips, hints and stat counts are localized in both Chinese and English, and rating changes are covered by **Undo last bulk** / single-row undo like human status marks.

### Card contents

Each card shows a thumbnail, auto badge (top-left), human badge (top-right, white outline), filename, character and score, effective rating plus raw `s/q/e` scores, one-line rating sanity verdict, AI generated / assisted / photo scores with badges, IP, general tags, failed-check reasons, and the manual rating buttons. Thumbnails are generated and cached server-side in `data\thumbs\` so the browser stays responsive.

### Rating sanity rules

PixAI's `rating` classes are **independent probabilities that do not sum to 1**, so high `e` and `q` simultaneously is normal. Verdicts combine the margin between the top two scores with Danbooru semantic tags:

| Verdict | Rule |
|---|---|
| OK | Top ≥0.41, margin over runner-up ≥0.30, consistent with tags |
| Near boundary | Margin 0.10–0.30; worth a quick glance |
| Borderline | Margin <0.10; must inspect the original image |
| Conflicts with tags | Model says q/s, but explicit organ / sexual-act tags are present (e.g. `pussy`, `penis`, `anus`, `cum`, `completely_nude`) |
| Missing e tags | Model says e, but no strong e tags found (possible false upgrade) |
| Low confidence | Top score <0.41 |
| No score | Corrupt or undecodable file |

The semantic line between `q` and `e` is **direct visibility of sexual organs or explicit sexual acts**, not merely nudity: `nipples` + `micro_bikini` is usually still `q`. Tags can also produce false positives, so the final call is always visual.

### AI-generation signal (weak reference, not a detector)

Full probabilities for `ai-generated`, `ai-assisted`, `official_art`, and `photo_(medium)` from the `meta` head are extracted into dedicated columns:

- `ai-generated ≥0.80` → `high_ai`
- `ai-generated ≥0.50` → `likely_ai`
- `ai-assisted ≥0.50`, or `≥0.25` with `ai-generated ≥0.20` → `ai_assisted`
- otherwise → `none`

These labels originate from Danbooru community annotations, generalize poorly to newer generators (SDXL / Flux / Qwen-Image), and **are used only for source stratification and rough filtering — never for automatic rejection or archive gating**. Metadata fingerprints are not reliable either: ComfyUI/SD `parameters` fields are typically stripped when JPGs are re-saved. Older CSVs without the dedicated columns automatically fall back to `raw_scores.meta`.

### One-click marking and keyboard shortcuts

- On Tagging & export → **Export scope**, each tile has **Pass / Maybe / Reject** keys and rating s/q/e/reset keys, plus a bulk-marking row above the preview.
- Bulk toolbar below the **Tagging & export** filter bar (its own current filter only): **Pass all (A)**, **Reject all (D)**, **Clear human marks**, **Undo last bulk** (up to 20 steps) and bulk rating. Photo management no longer offers bulk actions.
- Click a thumbnail on Tagging & export for the full-size modal with **Pass / Maybe / Reject**, rating overrides, a "Rating sanity" bar and "AI signal" details. Shortcuts: **A/1 pass, S/2 maybe, D/3 reject, ←/→ previous/next image, Esc close**; marking auto-advances for rapid triage. The Photo management dialog is view-only.

### Export

Choose **Current filter only** (default, exports exactly the rows shown) or **All rows** from the export scope dropdown, then click "Export reviewed CSV" to write `data\tagged\reviewed_<timestamp>.csv` from SQLite, preserving all columns plus `human_status`, `human_note`, `human_rating`, `original_file` and `archive_group`. When a manual rating override exists, the exported `rating` keeps the auto value and `human_rating` stores the override, so "Restore auto" still works after re-import. "Open export folder" reveals the directory in Explorer.

---

## 6. Tagging `data\raw` and Archiving

The workbench turns tagging → review → archiving into a closed loop.

### Tagging raw

Shows `raw pending N`; clicking **"Tag raw & load"** runs `tagger_filter.py` in the background with live progress, generates `auto_YYYYMMDD_HHMMSS.csv`, and loads it into the workbench. When a GPU-enabled Python is detected, a **ROCm GPU acceleration** or **CUDA GPU acceleration** checkbox appears (checked by default); on machines without one it is hidden and portable CPU is used. "Redetect GPU" reloads detection without restarting the server.

### Archive layout

```text
data\archived\<time>\<character>\<group>[\<AI bucket>]\<filename>
```

| Level | Options |
|---|---|
| Time | Date `YYYY-MM-DD` or batch `YYYYMMDD_HHMM` |
| Character | From `top_character`, sanitized; empty → `unknown` |
| Group | `Human decision` (pass/maybe/reject, default), `Rating s/q/e` (s_safe/q_questionable/e_explicit, respecting manual rating overrides), or `Auto decision` |
| AI bucket (optional) | When **"Split by AI generation"** is checked: `AI生成_高置信` / `AI生成_疑似` / `AI辅助` / `非AI_无信号` |

- By default **only human-reviewed images are archived**; check "Include unreviewed" to archive everything (e.g. purely by rating).
- "Preview archive" lists the count per target directory before anything moves; "Run archive" moves files with `_1` suffixes to avoid overwrites.
- **Archive scope**: the archive toolbar lives under **More tools** on Tagging & export. Choose **All rows** (default) or **Current filter only** (that page's independent filter, `tagxShown`) before previewing or running an archive. Already-archived rows are skipped, with a count in the preview; the server also refuses moves whose source is inside the archive root.
- "Undo last archive" restores a batch in place; every move is logged to `data\archived\_archive_log.jsonl`, and the latest batch remains undoable after a page reload.
- Archiving journals each move and updates `file` / `original_file` / `archived` / `archive_group` in a per-item SQLite transaction; a database failure compensates the file and log. The compatibility log is `data\archived\_archive_log.jsonl`. Partial undo updates only files actually restored, leaving failed moves and their database/log records aligned. If an image is ever missing, the card shows an "Image missing" label instead of a blank thumbnail.

Two common workflows:
1. **Review then archive**: Tag raw → filter "Human: Unreviewed" → mark pass/reject → run archive (default: human decision).
2. **Quick rating-only sort**: Tag raw → group = `Rating s/q/e` → check "Include unreviewed" (optionally "Split by AI generation") → run archive.

### Re-tagging archived images and restoring human decisions

Because `tagger_filter.py --input` accepts any directory, you can rebuild one complete CSV from the archive tree without moving files back to `raw`:

```bash
"<path-to-GPU-python>\python.exe" tagger_filter.py \
  --input "data\archived" --out "data\tagged\all_archived.csv" --device cuda
python\python.exe backfill_from_archive.py --csv "data\tagged\all_archived.csv"
```

`backfill_from_archive.py` reads `<time>\<character>\<group>[/<ai_group>]\<file>` to restore `human_status` (通过/待定/剔除 → pass/review/reject), carries over `human_rating` and `human_note` from older CSVs via `_archive_log.jsonl`, and appends `archive_group`. It is idempotent and backs up the original CSV once to `data\review\<stem>_pre_backfill.csv`.

### External data import and training-version management

The right side of the **Tagging & export** toolbar offers **Import external data** and **Batch manager**, so someone else's tagged dataset can be merged into your library with training provenance:

- **Import external data**: enter an image folder path (optionally a tagging CSV). Images are **copied** into `data\library\<batch>\` (originals untouched) and recorded under the batch name. Identical file content is reused on repeated import instead of creating duplicate copies. CSV paths are matched by absolute path or source-root-relative path first; a basename-only match is accepted only when it is unique, and ambiguous names abort the import. Two CSV formats are supported: this tool's 28-column format (lossless), or Danbooru-style `file, tags[, rating]` (tags split on comma/semicolon, rating mapped to s/q/e). Images not covered by the CSV are still imported bare for later tagging. Failed imports roll back database rows and remove newly created copies.
- **Confirmation dialogs**: exports (review CSV / 3-library index / merged batch export) and archiving also ask for confirmation and show how many rows will be written.
- **Collapsed by default**: both photo walls start collapsed and are toggled with a small **image-logo button** in the toolbar (state remembered); advanced toolbars (bulk + archive) also start collapsed behind **More tools / Hide tools** on Tagging & export. Filter bars stay visible so both pages can filter photos immediately. *Hide toolbars* works on both pages, collapsing every filter/advanced bar and the chips while keeping the top bar and common buttons; persisted, with a language-aware label.
- **Light / dark theme**: the moon / sun button in the top bar switches between the default dark theme and a light theme; the choice is stored in `localStorage`.
- **Visual hierarchy**: brand block with SVG navigation icons, frosted top bar, card-style toolbars, consistent radii / shadows / accent gradients, and clear breathing room between the toolbars and the image grid.
- **Four pages**: Photo management (home: basic filters, photo viewing, archive state), Tagging & export (full independent filters, raw tagging/GPU, inline marking, bulk review, archive execution, CSV & 3-library export, external import, batch manager), History, Audit log — switched via a left navigation sidebar with fade-in transitions.
- **Navigation sidebar**: toggle between detail and icon-only modes (the »/« button, remembered across sessions); when expanded its left edge drags to resize (150–380px, width remembered).
- **Motion**: view fade/slide transitions, panel slide-in, button/card transitions with press feedback, card hover lift, dialog fade-in.
- **Detail dialog**: fixed at about 88% of the screen with the image fitted adaptively; on Tagging & export the right-side action buttons (rating / pass / maybe / reject / navigation) stay in the same spot for every photo, while the Photo management dialog is view-only.
- **Panel closing**: archive preview, import, batch manager, export history and audit log panels keep their Close button pinned at the panel's top-right corner, always visible; Esc closes them too.
- **Confirmation dialogs**: every bulk action (pass all / reject all / apply rating / clear marks / mark batch trained) asks for confirmation and shows how many images it will touch; mistakes can be undone via *Undo last bulk*.
- **Filter granularity**: rating filter gains a *No rating* option; new filters for general tag-count range (min / max) and updated-date range (from / to) also apply to *export current filter*. The independent filter bar on Tagging & export covers file / character / tag / IP / status search, auto verdict, human status, rating, rating verdict, AI signal, archive, training status, batch, tag-count and date ranges. Date fields are locale-neutral `YYYY-MM-DD` text inputs (also accepting `YYYY/MM/DD`), so English mode never renders OS-localized year/month/day segments.
- **Audit log**: all key operations (state changes, bulk actions, undo, archive, undo archive, raw tagging, CSV import, dataset import, dataset mark/delete, exports, export-record deletion) are written to the SQLite `audit_log` table; the *Audit log* dialog shows the last 300 entries.
- **Export history**: every export is recorded in the SQLite `export_history` table (filename, scope, filters, row count, time); the *Export history* dialog lists and deletes records (records only — CSV files stay on disk).
- **Batch manager**: each batch shows source, image count, trained count and train status, with actions **Mark trained / Unmark / Delete records**. Deleting removes only the batch's database records — image files and CSVs on disk are kept. The `own` batch (original local data) can be marked trained/untrained but cannot be deleted, and `own` cannot be used as an import batch name.
- **Training exclusion**: once a batch is marked trained, set **Training status: Untrained** on the Tagging & export filter bar to exclude it from the export scope; export and bulk actions follow that page's filters, so the same data is never trained on twice.
- **Merged export**: tick batches in the batch manager (`own` is checked by default) → **Export checked batches merged** to combine your images with external batches into one CSV (two new columns `dataset` and `trained`; older CSVs without these columns import as `own` / untrained, fully backward compatible).

### Page responsibilities (both pages show photos)

The two pages keep **fully independent filter states** (`photoFilters` / `tagxFilters`) and never read or write each other's controls. Responsibilities follow the image lifecycle:

| Page | Data | Owns | Photo wall |
|---|---|---|---|
| Photo management | Images already in the library (SQLite / CSV) | **Three things only**: filter with its own controls, view photos and their details, check archive state (archive-status filter). No tagging, bulk actions, export or archive execution | Full cards (this page's filter), view only; clicking opens a larger image with details, no marking controls |
| Tagging & export | Pre-ingest raw queue + outgoing export scope | **Full independent filters** (incl. training status & batch), quick scope, raw tagging / GPU, inline human decisions & rating overrides on tiles, bulk review, **archive execution / undo**, external import, batch manager & training marks, CSV / 3-library export | Compact tiles, **Export scope** by default, switchable to **Raw queue**; export-scope tiles can be marked directly |

- **Archive execution belongs to Tagging & export**: the archive toolbar (preview / run / undo / hierarchy) sits under **More tools** there, and its *Current filter only* scope follows that page's filter result (`tagxShown`). Photo management only filters and displays archive state; it never moves files.
- **Archiving is idempotent**: images already inside the archive folder are never archived again. `archivePlan()` skips `archived=1` rows and the preview reports how many were skipped; `/api/archive` also rejects any source under the archive root. This avoids the old behaviour of renaming files to `_1`, hopping between hierarchy folders and polluting the archive log.
- **Independent, complete and linked filters**: each page reads only its own controls, so changing the photo-page search never changes the tagging page's preview or export scope. The Tagging & export bar covers file / character / tag / IP / status search, auto verdict, human status, rating, rating verdict, AI signal, archive status, training status, batch, tag-count and date ranges. **Active filters** chips, **Clear filters**, **Quick scope** (Pull untagged / Only maybe / Only rejected) and the bulk-marking row all live **inside that same filter bar**, linked to the **Raw queue / Export scope** switch in the ingest bar, the stat line, the export scope, the preview wall and the exported ids. Switching to *All rows* clearly marks filters inactive and disables the quick-scope chips.
- **No detail dialog required**: preview tiles carry pass / maybe / reject keys and s/q/e/reset rating keys that act in place; the bulk-marking row, detail dialog (A/S/D shortcuts) and bulk-review toolbar are on the same page. Everything goes through `applyState`, keyed by image id; Photo management cards and dialog are view-only.
- **No standalone preview row**: the photo preview is toggled by a small logo button in the toolbar, and the **Raw queue / Export scope** switch sits with the ingest / tagging controls instead of its own row. Both walls and the advanced toolbars start collapsed, with remembered state.
- **Raw images cannot be marked**: they are not in the database yet, so their dialog only shows the image and paging controls, with a hint to run **Tag raw & load** first. Once tagging finishes the wall switches to **Export scope**.
- **What you see is what you export**: "Current filter only" passes the exact image ids shown on the page to the server; the preview order stays stable when marking, and drives the detail dialog, bulk actions and exported ids.

The database schema is upgraded to v2: a new `datasets` table plus `images.dataset` / `images.trained` columns. Existing databases migrate automatically on first connect; all pre-existing rows land in the `own` batch as untrained.

### Rolling back incompletely tagged archived images to `raw`

Images already auto-accepted (`status=auto_accept`) do not need re-tagging. To pull only the remaining ones back for manual work, double-click `rollback_to_raw.bat` (Chinese: `回退待复核到raw.bat`), or run:

```bash
python\python.exe rollback_to_raw.py --scope review --lang en        # dry run, no changes
python\python.exe rollback_to_raw.py --apply --scope review --lang en # execute
```

The default `review` scope selects archived rows with `status=review`, broken paths, or empty `human_status`, **moves** (never deletes) them into `data\raw`, and updates SQLite (`archived=0`, `human_status=''`, `state_history`), `_archive_log.jsonl`, and `data\tagged\all_archived.csv` in sync. Use `--scope broken` for broken/unreviewed only, or `--scope all` for the whole archive. Then filter **Unarchived / Human: Unreviewed** in the workbench and finish the manual decisions — no extra auto-tagging pass required.

---

## 7. GPU Acceleration and Cross-Machine Use

The portable Python ships with CPU-only torch (universal, ~10 s/image). If the target machine already has a ComfyUI environment with GPU-enabled torch, the workbench detects and reuses it — no multi-GB CUDA/ROCm wheels inside the portable package:

1. `gpu_python.txt` in the package root (manual Python path(s), highest priority)
2. Environment variable `TAGGER_GPU_PYTHON`
3. Auto-scan common paths on all drives (at drive root and under common first-level folders such as `ai`, `Apps`, `Software`, `Tools`): `StabilityMatrix\Data\Packages\ComfyUI\venv\Scripts\python.exe`, `ComfyUI\venv\Scripts\python.exe`, `ComfyUI_windows_portable\python_embeded\python.exe`
4. Portable Python itself

Each candidate is probed with `torch.cuda.is_available()`; `torch.version.hip` distinguishes AMD ROCm from NVIDIA CUDA. Both use `--device cuda`. Speedup over CPU depends on the GPU model and driver; the first call may include one-time driver/kernel initialization.

Direct GPU command example (replace the interpreter path with your own GPU-enabled Python):

```bash
"<path-to-GPU-python>\python.exe" tagger_filter.py \
  --input "data\raw" \
  --device cuda
```

> `gpu_python.txt` contains machine-specific paths — **do not commit it to git**. The repository ships `gpu_python.txt.example` instead.

---

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| Bat flashes and closes / `ModuleNotFoundError` | Run `安装依赖.bat` or `install_deps.bat` first; check network / proxy |
| Port 8765 already in use | Another workbench instance is running — refresh the browser, or use `--port 8766` |
| Code changes not reflected in the page | On Windows multiple Python processes can listen on 8765; kill the old `python.exe` by PID and restart |
| Card shows "No score" | Corrupt file (e.g. mismatched extension) or decode failure; reject it |
| Many `unknown` / `no_high_conf_character` | Cropping, occlusion or low resolution lowered character confidence; use manual review or CCIP character clustering later |
| Unsure about a q/e boundary | Filter "Rating sanity = Borderline-conflict", check `\|e−q\|` and semantic tags, then decide visually |
| HEIC / AVIF images are skipped | Make sure `pillow-heif` is installed (run `安装依赖.bat` / `install_deps.bat`); supported extensions are listed in Section 1 |
| Does ComfyUI need a restart? | No. This is an independent preprocessing workflow; it registers no ComfyUI nodes and never modifies an existing ComfyUI installation |

---

## 9. Downstream Integration

The output is ready for prompt engineering:

- `top_character` + `character_candidates` → character anchor library (`character_id`)
- `general_tags` + `style_tags` + `copyright_tags` → style clusters and Danbooru prompt anchors
- `rating` / `nsfw_level` → three-tier NSFW prompt and negative-prompt routing (s→1, q→2, e→3)
- `human_status=pass` + archive folders → semantic verification and natural-language captioning with a multimodal LLM such as qwen4-35b-a3b, and later per-style / per-character LoRA training

Run "tag → review → archive" on your current set first to validate the `tagger_thresholds.json` profile, then scale up to 120–150 images (4–5 style clusters × 25–30 images).
