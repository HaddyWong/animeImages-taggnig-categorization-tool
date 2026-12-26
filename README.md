# ComfyUI Tagger Portable Toolkit

> 中文文档：[README_CN.md](README_CN.md) · Repository: https://github.com/HaddyWong/animeImages-taggnig-categorization-tool.git

An all-in-one portable toolkit for **batch tagging → confidence-based filtering → human review → rating/AI-aware archiving → export** of anime / 2D game character reference images.

It runs completely independently of ComfyUI and never modifies any existing ComfyUI installation. The whole folder can be copied to any Windows x64 machine and used by double-clicking a `.bat` file. The tagging model is `pixai-labs/pixai-tagger-v1.0`, which outputs 30,877 Danbooru-style tags with per-tag confidence scores across six categories (general / character / style / copyright / meta / rating). Its purpose is to prepare a clean character, style and rating reference library for a downstream **"LLM generates structured prompts → ComfyUI batch generation"** pipeline.

## Highlights

- **Zero-config portable**: embedded Python 3.12.10 with pinned dependencies from official sources; launchers auto-install anything missing.
- **Human review workbench**: local HTTP service + single-page frontend, Chinese/English i18n, light/dark themes, in-place card marking and rating without opening a detail dialog.
- **SQLite as the single source of truth**: `data\tagger.db` stores paths, auto tags, human decisions, change history, archive moves, batches and export history; CSVs are an interchange format only.
- **What you see is what you export**: both reviewed CSV and the three-library index follow the same *Current filter only / All rows* scope, sharing one stable id order across preview, bulk actions and exports.
- **Data safety**: decode failures separated from model failures; ambiguous external imports abort and roll back; SHA-256 content dedup; per-item archive transactions with compensation; undo guarded against state-type mixing and stale overwrites.

---

## 1. Directory Layout

```text
animeImages-taggnig-categorization-tool\
├── 启动复核台.bat / start_review.bat         Double-click: launch the Web review workbench (zh / en)
├── 一键打标.bat / tag_images.bat             Double-click: tag data\raw or a dragged folder
├── 安装依赖.bat / install_deps.bat           Double-click: install Python + dependencies from official sources
├── 下载模型权重.bat / download_models.bat    Double-click: download PixAI Tagger model weights
├── 安装GPU依赖.bat / install_gpu_deps.bat   Double-click: detect GPU and download driver dependencies + GPU torch
├── 回退待复核到raw.bat / rollback_to_raw.bat Double-click: move pending/broken archived images back to raw
├── anime_tagger\                            Implementation package
│   ├── review_web.py       HTTP routes and single-page frontend (embedded CSS/HTML/JS)
│   ├── db.py               SQLite schema, migration, queries, archiving, export and 3-library index
│   ├── tagger.py           Tagging inference and confidence filtering
│   ├── backfill.py         Restore human review fields from archive folders
│   ├── rollback.py         Move pending/broken archived images back to raw
│   ├── downloads.py        Model weight download (--mirror / --force)
│   ├── gpu_setup.py        GPU / driver dependency detection and runtime installation
│   └── constants.py        Shared paths and image extensions
├── review_gui.py / tagger_db.py / tagger_filter.py
├── backfill_from_archive.py / rollback_to_raw.py / download_models.py / gpu_setup.py
│                           Thin compatibility launchers; existing commands keep working
├── tests\                  Regression tests (temporary databases and images only)
├── tagger_thresholds.json  Balanced-profile thresholds
├── gpu_python.txt.example  Template for manual GPU Python path (copy to gpu_python.txt)
├── requirements.txt / requirements_torch.txt  Pinned dependencies
├── README.md / README_CN.md   English / Chinese documentation
├── python\                 Embedded Python 3.12.10 + site-packages (CPU mode, excluded from git)
├── python_gpu\             Isolated GPU Python environment (installed on demand, excluded from git)
├── downloads\              Downloaded driver installers and bootstrap scripts (excluded from git)
├── models\pixai-tagger-v1.0\  Model weights (~1.9 GB, excluded from git)
└── data\
    ├── raw\                Untagged source images
    ├── tagged\             Auto-tagging CSVs and human-reviewed exported CSVs
    ├── review\             Low-confidence review lists and CSV backups
    ├── index\              3-library index CSVs (character / style / pose)
    ├── thumbs\             420px JPEG thumbnail cache (keyed by path md5)
    ├── tagger.db           Local SQLite database (excluded from git)
    └── archived\           Archived photos by hierarchy + _archive_log.jsonl
```

All script paths are resolved relative to their own location; there are no hardcoded drive letters. A fresh clone ships the empty folder skeleton via `.gitkeep`, and every `.bat` launcher also recreates missing directories. Supported image formats: `.jpg`, `.jpeg`, `.jfif`, `.png`, `.webp`, `.bmp`, `.tif`, `.tiff`, `.gif`, `.avif`, `.heic`, `.heif` (animated GIFs use the first frame; HEIC/HEIF via `pillow-heif`).

---

## 2. Quick Start

### 2.1 First run on a new Windows machine

1. Copy the entire folder to the target Windows x64 machine and put images into `data\raw` (or drag an image folder onto `一键打标.bat`).
2. Double-click `一键打标.bat` (Chinese) or `tag_images.bat` (English). Each launcher checks `python\python.exe` and dependencies, calling `安装依赖.bat` / `install_deps.bat` to install from official sources if anything is missing.
3. If downloads are slow or blocked, enable your system proxy first; `pip` honors `HTTP_PROXY` / `HTTPS_PROXY`.
4. Double-click `启动复核台.bat` (Chinese) or `start_review.bat` (English) and open `http://127.0.0.1:8765`. New CSVs are imported into `data\tagger.db` automatically, showing all ingested images by default (unreviewed first, then most recently updated). No CSV selection is needed.

The launcher language determines console messages, initial Web UI language, and background tagging logs; the header dropdown switches UI language at any time.

### 2.2 Model weights

On a fresh clone / slim package, double-click `下载模型权重.bat` (Chinese) or `download_models.bat` (English) to pull `pixai-labs/pixai-tagger-v1.0` (~1.9 GB) into `models\pixai-tagger-v1.0\`. It skips download when key files are already present and only needs `huggingface_hub` (auto-installed from official PyPI if missing) — no need to install CPU torch just to fetch weights.

| Usage | Command |
|---|---|
| Mirror (if Hugging Face is slow/blocked) | `下载模型权重.bat --mirror` / `download_models.bat --mirror` |
| Re-check / re-download | `下载模型权重.bat --force` / `download_models.bat --force` |
| Advanced: manual CLI | `python\python.exe download_models.py --lang en --mirror` |

The mirror uses `https://hf-mirror.com`; `HF_ENDPOINT` is also honored.

### 2.3 Manual dependency installation and distribution slimming

`安装依赖.bat` / `install_deps.bat` is idempotent and runs: download Python 3.12.10 embeddable (if missing) → write `python312._pth` (with `Lib\site-packages`, `import site`) → bootstrap pip (if missing) → install CPU-only `torch==2.16.0+cpu` / `torchvision==0.29.2+cpu` from the PyTorch CPU index → install `transformers==5.27.1`, `timm==1.0.32`, `Pillow==13.0.0`, `pillow-heif==1.9.0`, `numpy==2.5.5`, `huggingface_hub==2.8.0`, `safetensors==0.8.0` from PyPI → import self-check.

For distribution, delete `python\Lib\site-packages` (~2 GB) while keeping `python\python.exe` and `python312._pth`; or delete the whole `python\` folder and let the launcher restore it on first use.

---

## 3. CLI Reference

Use the bundled `python\python.exe`. Root-level `.py` files are thin compatibility launchers (portable Python's isolated mode does not add the script directory to `sys.path`, so each launcher inserts the project root explicitly).

| Script | Main flags |
|---|---|
| `tagger.py` (`tagger_filter.py`) | `--input` (default `data\raw`, recursive), `--out` (default `data\tagged\auto_<timestamp>.csv`), `--review` (default `review_<out name>`), `--model`, `--thresholds`, `--device cpu\|cuda`, `--min-score 0.05`, `--inspect`, `--limit`, `--lang zh\|en` |
| `review_web.py` (`review_gui.py`) | `--port 8765`, `--data-dir` (default `data`), `--no-browser`, `--lang zh\|en` |
| `db.py` (`tagger_db.py`) | `--db`, `--data-dir`, `--no-migrate`, `--export-index`, `--lang` |
| `rollback.py` (`rollback_to_raw.py`) | `--apply` (omit for dry-run), `--scope review\|broken\|all`, `--db`, `--data-dir`, `--lang` |
| `backfill.py` (`backfill_from_archive.py`) | `--data-dir`, `--csv`, `--lang` |
| `downloads.py` (`download_models.py`) | `--mirror`, `--force`, `--lang` |

`--device cuda` works on both AMD ROCm and NVIDIA CUDA; a custom GPU Python can also be set in `gpu_python.txt` (see `gpu_python.txt.example`).

---

## 4. Tagging and Thresholds

`tagger.py` recursively scans the input directory and writes a main CSV plus a `review_` list; temporary `.part` files prevent partial outputs. Model/GPU/system errors abort the whole batch with a non-zero exit code and clean up temporary CSVs; the `.bat` launchers check `errorlevel` and never report success by mistake. Unreadable images are recorded as `reject` and processing continues.

Balanced-profile thresholds (`tagger_thresholds.json`; PixAI v1.0 defaults lean toward recall, e.g. `character` 0.27):

| Setting | Value | Effect |
|---|---:|---|
| `general` | 0.35 | At least `min_general_tags` (5) general tags above threshold |
| `character` | 0.75 | High-confidence named-character threshold |
| `character_recall` | 0.27 | Candidate-character recall threshold; top-2 gap < `runner_up_margin` (0.10) → `ambiguous_character` |
| `rating` | 0.41 | At least one rating class reaches consensus |
| `style` / `copyright` / `meta` | 0.30 / 0.50 / 0.20 | Recorded only, not hard gates |
| `min_general_tags` | 5 | Minimum general tag count |
| `runner_up_margin` | 0.10 | Runner-up character score margin |

Auto status (`status`):

- `auto_accept`: ≥5 general tags, named character ≥0.75, rating consensus ≥0.41, no character ambiguity
- `review`: missing one of the above, but not obviously invalid
- `reject`: <2 general tags and no high-confidence character (typically corrupt, non-anime, or heavily cropped)

`reasons` lists failed checks: `few_general_tags`, `no_high_conf_character`, `ambiguous_character`, `no_rating_consensus`. `--min-score` defaults to `0.05` (`meta` internally uses `0.001` to reliably capture AI-signal tags).

CSV has **30 columns**: `file`, `status`, `reasons`, `top_character`, `char_score`, `runner_up_character`, `runner_up_score`, `top_style`, `style_score`, `rating`, `rating_score`, `general_tag_count`, `general_tags`, `style_tags`, `copyright_tags`, `character_candidates`, `ai_generated_score`, `ai_assisted_score`, `official_art_score`, `photo_medium_score`, `ai_signal`, `raw_scores`, `human_status`, `human_note`, `human_rating`, `original_file`, `archive_group`, `archived`, `dataset`, `trained`. Tag lists are `|`-separated; `raw_scores` is a category-truncated JSON map.

---

## 5. Human Review Workbench

Service at `http://127.0.0.1:8765`. Chinese/English dictionaries (`I18N.zh` / `I18N.en`) are fully aligned; UI state (theme, language, sidebar, wall expansion, tidy, export scope) is persisted in `localStorage`.

### 5.1 Four views and responsibility boundaries

| View | Owns |
|---|---|
| **Photo management** `#view-photo` | Filtering, photo wall (expanded by default; toggle with the small logo button), **view-only** detail dialog, archive status filter, Hide toolbars |
| **Tagging & export** `#view-tagx` | Full independent filters + quick scopes, raw tagging / GPU redetect, in-place decisions (Pass/Maybe/Reject) and rating (s/q/e/reset) on tiles, bulk actions, archive execution / undo, reviewed CSV & 3-library index export, external import and batch manager |
| **History** `#view-hist` | State change history and undo entry |
| **Audit log** `#view-audit` | Latest 300 audited operations |

The two photo pages have **fully independent filter states** (`photoFilters` 11 fields / `tagxFilters` 13 fields, sharing `filterRows()`): Photo management has no tagging, export, bulk actions or archive execution; Tagging & export controls use the `tx` prefix and add training status + batch filters. The sidebar supports detail / icon-only modes and drag resizing (150–380px); dark (default) / light themes are switchable.

### 5.2 Filtering and marking

Combinable filters: keyword, auto decision (`status`), human status (`human_status`), effective rating (including manual overrides), rating sanity, AI signal, archive status, training status, batch, general tag-count range, updated-date range. Date fields are locale-neutral `YYYY-MM-DD` text (also accepting `/`). A typical review queue is **Auto: review + Human: Unreviewed + Unarchived**.

- **In-place marking**: Tagging & export preview tiles carry Pass / Maybe / Reject and s/q/e/reset keys directly; no detail dialog needed. All actions are keyed by image `id` and use a cached stable order (`tagxList()`), so marking never makes cards jump.
- **Detail dialog**: only the Tagging & export dialog can mark. Shortcuts: **A/1 pass, S/2 maybe, D/3 reject, ←/→ previous/next, Esc close**; marking auto-advances. The Photo management dialog is view-only. The dialog uses ~88% of the viewport with fixed-position action buttons.
- **Bulk and undo**: Pass all / Reject all / Clear human marks / Apply rating / Undo last bulk (up to 20 steps), all with confirmation dialogs showing affected counts. Changes are recorded in `state_history` with UUID batch IDs; undo only accepts `source='ui'` batches on `human_status/human_rating/human_note` and refuses to overwrite rows changed later.

### 5.3 Card contents and rating rules

Cards show a thumbnail, auto badge (top-left), human badge (top-right, white outline), filename, character and score, effective rating plus raw `s/q/e` scores, one-line rating sanity verdict, AI generated / assisted / photo scores and badges, IP, general tags, failed-check reasons and manual rating buttons. 420px JPEG thumbnails are generated and cached server-side in `data\thumbs\`.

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

**AI-generation signal** (weak Danbooru meta-head reference, not a detector): `ai-generated ≥0.80` → `high_ai`; `≥0.50` → `likely_ai`; `ai-assisted ≥0.50`, or `≥0.25` with `ai-generated ≥0.20` → `ai_assisted`; otherwise `none`. Used only for source stratification and rough filtering, never for automatic rejection or archive gating. Do not rely on `parameters` metadata (usually stripped when JPGs are re-saved); older CSVs fall back to `raw_scores.meta`.

---

## 6. Export

The **Export scope** dropdown (`expscope`) applies to **both reviewed CSV and the three-library index**:

- **Current filter only** (default): exports the exact image ids shown on the page; preview, dialog, bulk actions and export share `tagxList()`'s stable order.
- **All rows**: ignores filters and exports the entire library; the UI marks "All rows (filters inactive)" and disables quick-scope chips.

### 6.1 Export reviewed CSV

Writes `data\tagged\reviewed_<timestamp>.csv` with all 30 columns plus `human_status`, `human_note`, `human_rating`, `original_file`, `archive_group`. With a manual rating override, `rating` keeps the auto value while `human_rating` stores the override, so **Restore auto** still works after re-import. Each export is recorded in `export_history` and `audit_log`; the Export history dialog can list or delete records (records only, CSV files stay on disk).

### 6.2 Export three-library index

Uses the **same export scope** to write `data\index\index_character.csv` (`name,count,avg_score`), `index_style.csv` (`name,count`) and `index_pose.csv` (`name,count`) — tag-**frequency** summaries for character / style+copyright / pose+composition anchors, capped at 200 tags per library. The confirmation and completion dialogs explicitly state the scope, the number of images used, and that the output is tag counts rather than image rows.

> The three-library index is a tag aggregation, not a per-image training manifest: it has no image paths, representative samples or quality filters, and cannot be treated as a complete training dataset.

### 6.3 External data import and training-version management

- **Import external data**: enter an image folder path (optionally a tagging CSV); images are **copied** into `data\library\<batch>\` (originals untouched) and ingested under the batch name. CSV supports this tool's 30-column format or Danbooru-style `file, tags[, rating]`. Paths are matched by absolute path or source-root-relative path first; a basename-only match is accepted only when unique, and ambiguous names abort and roll back. Copy mode reuses identical content by SHA-256, avoiding duplicate `_1` files. Images not covered by the CSV are still ingested for later tagging. Failed imports roll back database rows and remove newly created copies.
- **Batch manager**: shows source, image count, trained count and train status, with **Mark trained / Unmark / Delete records**. Deleting removes only the database records; disk images and CSVs are kept. The `own` batch (original local data) can be marked trained/untrained but cannot be deleted or reused as an import batch name.
- **Merged export**: tick batches in the batch manager (`own` checked by default) → **Export checked batches merged** to combine local and external batches into one CSV with `dataset` and `trained` columns. After training, mark the batch trained and filter **Training status: Untrained** to avoid training on the same data twice.

---

## 7. Archiving and Rollback

The workbench closes the loop tagging → review → archiving. Archive tools live under **More tools** on the Tagging & export page.

```text
data\archived\<time>\<character>\<group>[\<AI bucket>]\<filename>
```

- **Scope**: **All rows** (default) or **Current filter only** (follows that page's independent filter `tagxShown`), shared by preview and execution. Already-archived rows are skipped with a count in the preview; `/api/archive` also refuses moves whose source is inside the archive root (idempotent).
- **Grouping**: `Human decision` (pass/maybe/reject, default), `Rating s/q/e` (s_safe/q_questionable/e_explicit, respecting manual rating overrides), or `Auto decision`. By default **only human-reviewed images are archived**; check "Include unreviewed" to archive everything by rating.
- **Hierarchy**: default `Time → Character → Group`. Four dropdowns can combine and reorder Time / Character / Human decision / Rating s-q-e / Auto decision / AI generation (duplicates ignored, filename last). Checking "Split by AI generation" adds `AI生成_高置信` / `AI生成_疑似` / `AI辅助` / `非AI_无信号`. With a custom hierarchy, `backfill_from_archive.py`'s legacy layout assumption no longer applies — use CSV import to restore human decisions.
- **Execution and undo**: **Preview archive** shows target directory counts before **Run archive** moves files (`_1` suffix avoids overwrites). Each move updates the file, journal and SQLite in a per-item transaction, with compensation if the DB fails. Every move is logged to `data\archived\_archive_log.jsonl`; **Undo last archive** restores a batch in place, and partial undo updates only files actually restored. Missing images show an "Image missing" label instead of a blank thumbnail.

**Re-tagging archived images**: `tagger.py --input` accepts any directory, so you can rebuild a complete CSV from the archive tree without moving files back to `raw`:

```bash
"<path-to-GPU-python>\python.exe" tagger_filter.py --input "data\archived" --out "data\tagged\all_archived.csv" --device cuda
python\python.exe backfill_from_archive.py --csv "data\tagged\all_archived.csv"
```

`backfill_from_archive.py` reads `<time>\<character>\<group>[/<ai group>]\<file>` to restore `human_status`, carries over `human_rating` and `human_note` via `_archive_log.jsonl`, appends `archive_group`, and backs up the original CSV once to `data\review\<stem>_pre_backfill.csv`.

**Rolling back pending/broken images to `raw`**: double-click `rollback_to_raw.bat` (Chinese: `回退待复核到raw.bat`), or run:

```bash
python\python.exe rollback_to_raw.py --scope review --lang en        # dry run, no changes
python\python.exe rollback_to_raw.py --apply --scope review --lang en # execute
```

Default `review` scope selects archived rows with `status=review`, broken paths, or empty `human_status`, **moves** (never deletes) them into `data\raw`, and updates SQLite (`archived=0`, `human_status=''`, `state_history`), `_archive_log.jsonl` and `data\tagged\all_archived.csv` in sync. `--scope broken` targets broken/unreviewed only; `--scope all` rolls back the whole archive.

---

## 8. Database and Reliability

`data\tagger.db` (schema version 3) has 8 tables: `meta`, `images`, `image_tags` (`image_id` + category + tag + score), `datasets`, `state_history`, `archive_moves`, `audit_log`, `export_history`. On first start of an empty database, migration imports `data\tagged\*.csv` and `data\archived\_archive_log.jsonl`, resolves old raw paths through the log, and backfills `human_status` from archive folders.

Three state layers: auto layer (`status`, `rating`, AI signal, tags) refreshed on re-tagging; human layer (`human_status`, `human_rating`, `human_note`) always takes precedence and is never overwritten; lifecycle layer (`file`, `original_file`, `archived`, `archive_group`).

Hardened boundaries:

- Human undo accepts only `source='ui'` human fields with UUID batch IDs, never archive/training history.
- CSV import rolls back all rows on error; an existing non-empty `original_file` is never overwritten by a blank value on re-tagging.
- Decode failures become `reject`; model/GPU/system errors abort non-zero and clean temporary CSVs.
- External import prefers full paths, aborts on ambiguous basenames, and deduplicates by SHA-256.
- Archiving uses per-item transactions, pre-checks unregistered files, compensates on DB failure, and undoes only actually restored items.

---

## 9. Tests and Development

```bash
"F:\comfyui-tagger\python\python.exe" -m unittest discover -s tests -v
```

**24** regression tests, all using temporary SQLite databases and temporary images — never touching the real library:

| Test file | Count | Coverage |
|---|---:|---|
| `test_db_regressions.py` | 7 | New/legacy CSV import, whole-import rollback, human undo boundaries, archive transactions and partial undo |
| `test_archive_api.py` | 4 | Archive API validation, DB failure compensation, undo history isolation, partial undo alignment |
| `test_tagger_errors.py` | 3 | Bad image continues, model error non-zero exit, temporary CSV cleanup |
| `test_import_dataset.py` | 4 | Ambiguous basename rollback, content hash dedup, path ownership, `original_file` preservation |
| `test_export_index_scope.py` | 3 | Row-scoped 3-library aggregation, scoped export files, API `scope`/`ids` and empty results |
| `test_gpu_setup.py` | 3 | Hardware/driver status report, missing interpreter probe, CPU/GPU mode persistence and validation |

The frontend remains embedded in `review_web.py` (~2,500 lines); there are no automated DOM tests yet.

---

## 10. GPU Acceleration, Driver Detection and Mode Selection

The portable Python ships with CPU-only torch (universal, ~10 s/image). GPU dependencies are **fully isolated** in `python_gpu\`, so CPU mode always works and users can freely pick **Auto / CPU / GPU mode** in the workbench header (persisted in `data\gpu_mode.txt`).

### 10.1 Driver dependency detection during dependency install

`安装依赖.bat` / `install_deps.bat` calls `gpu_setup.py --check` after installing CPU dependencies, detecting the actual GPU and its driver dependencies on the current machine:

| Vendor | GPU detection | Driver dependencies | GPU torch |
|---|---|---|---|
| AMD | `Win32_VideoController` name contains AMD / Radeon | `System32\amdhip64_7.dll` / `amdhip64_6.dll` / `amdhip64.dll`, `HIP_PATH` / `ROCM_PATH`, `C:\Program Files\AMD\ROCm`, `python_gpu\...\_rocm_sdk_core\bin` | AMD official `repo.radeon.com/rocm/windows/rocm-rel-7.2.1/` `rocm_sdk_core` / `devel` / `libraries_custom` + `torch 2.9.1+rocm7.2.1` (cp312; HIP SDK 7.2.1 needs Adrenalin 26.2.2+) |
| NVIDIA | Name contains NVIDIA | `nvidia-smi`, `System32\nvcuda.dll` / `nvml.dll` and driver version | PyTorch official `download.pytorch.org/whl/cu128` `torch 2.9.1+cu128` + `torchvision 0.24.1+cu128` (CUDA 12.8 runtime ships in pip wheels; needs a matching NVIDIA driver) |

### 10.2 Automatic download when dependencies are missing

Double-click `安装GPU依赖.bat` (Chinese) or `install_gpu_deps.bat` (English):

1. Detects GPU and driver dependencies. If AMD lacks the HIP runtime, downloads the ~1.75 GB official HIP SDK installer (`AMD-Software-PRO-Edition-26.Q3-Win11-For-HIP.exe`, bundling PRO 26.Q3 driver) into `downloads\` and prints the elevated silent-install command (`Start-Process ... -ArgumentList '-install','-install-log',... -NoNewWindow -Wait`); if NVIDIA lacks a driver, prints the official driver download page.
2. Copies the embedded Python runtime to `python_gpu\` (without CPU torch), bootstraps pip, then installs matching GPU torch, ROCm SDK and remaining dependencies from official sources.
3. Verifies `torch.cuda.is_available()`; once successful, select **GPU mode** in the workbench header.

CLI: `python\python.exe gpu_setup.py --check [--status-json] [--lang en]`; `python\python.exe gpu_setup.py --install [--install-driver] [--vendor amd|nvidia]`. `--install-driver` also downloads the driver installer (AMD installation still requires Administrator privileges).

### 10.3 Mode selection and reuse of existing GPU environments

The header **Auto / CPU / GPU** dropdown controls whether tagging uses the GPU; Tagging & export also has a **GPU acceleration** checkbox and **Redetect GPU** button. Even without `python_gpu\`, the workbench probes existing GPU Pythons in this order:

1. `python_gpu\python.exe` (installed by this tool)
2. `gpu_python.txt` in the package root (manual path(s), highest override priority)
3. Environment variable `TAGGER_GPU_PYTHON`
4. Auto-scan common paths on all drives (at drive root and under `ai`, `Apps`, `Software`, `Tools`): `StabilityMatrix\Data\Packages\ComfyUI\venv\Scripts\python.exe`, `ComfyUI\venv\Scripts\python.exe`, `ComfyUI_windows_portable\python_embeded\python.exe`

Each candidate is probed with `torch.cuda.is_available()`; `torch.version.hip` distinguishes AMD ROCm from NVIDIA CUDA. Both use `--device cuda`. `gpu_python.txt` contains machine-specific paths — **do not commit it to git**.

---

## 11. Troubleshooting and Known Limitations

| Symptom / Topic | Explanation / Fix |
|---|---|
| Bat flashes and closes / `ModuleNotFoundError` | Run `安装依赖.bat` or `install_deps.bat`; check network / proxy |
| Slow downloads or blocked Hugging Face | Enable your system proxy; use `下载模型权重.bat --mirror` or set `HF_ENDPOINT` |
| New AMD PC stuck in CPU mode | Usually missing the HIP runtime (`amdhip64_*.dll`): run `安装GPU依赖.bat` to download the AMD HIP SDK installer, install it elevated (needs Adrenalin 26.2.2+ driver), rerun the script, then select **GPU mode** |
| New NVIDIA PC stuck in CPU mode | Confirm `nvidia-smi` works and the driver supports CUDA 12.8; then run `安装GPU依赖.bat` to install CUDA torch into `python_gpu\` |
| Port 8765 in use / stale page code | `allow_reuse_address` is enabled; after restarting, confirm with `netstat -ano \| findstr 8765` that **exactly one** instance is LISTENING, otherwise requests randomly hit the old HTML |
| Card shows "No score" | Corrupt file (e.g. mismatched extension) or decode failure; reject it |
| Many `unknown` / `no_high_conf_character` | Cropping, occlusion or low resolution lowered character confidence; use manual review or later same-character clustering |
| Unsure about a q/e boundary | Filter "Rating sanity = Borderline-conflict", check `\|e−q\|` and semantic tags, then decide visually |
| HEIC / AVIF images skipped | Make sure `pillow-heif` is installed (re-run the dependency installer); see Section 1 |
| Does ComfyUI need a restart? | No. This is an independent preprocessing workflow; it registers no ComfyUI nodes and never modifies an existing ComfyUI installation |
| Exported CSV overwrote a previous one | Filename precision is date/minute and `open("w")` overwrites silently; rename important exports |
| Raw preview incomplete | `/api/raw` previews only the first 200 images; tagging itself is not limited |
| Can the 3-library index be used for training? | No. It is a tag-frequency table; before training, filter same-theme data, drop censored/low-quality images, compose captions and normalize sizes |
| Local service security boundary | Trusted local use only: no Host/Origin checks or session token, `/img?path=` can read any local image path, write endpoints do not enforce JSON or a body size limit |
| Other open items | Tagging/archiving concurrency and program-level single instance, startup reconciliation after archive crashes, `rollback_to_raw` file/DB compensation, stale `archive_moves` after batch deletion, human status value validation, `sync_tags()` only triggered by general/raw_scores changes, no offline threshold reclassification |

---

## 12. Downstream Integration

Typical pipeline: `data\raw` → auto-tag and ingest → filter **Auto: review + Human: Unreviewed + Unarchived** on Tagging & export → mark in place → run archive → export reviewed CSV and 3-library index with **Current filter only** → feed prompt routing and dataset curation.

| Output | Downstream use |
|---|---|
| `top_character` + `character_candidates` | Character anchor library (`character_id`) |
| `general_tags` + `style_tags` + `copyright_tags` | Style clusters and Danbooru prompt anchors |
| `rating` / `human_rating` | s / q / e prompt and negative-prompt routing |
| `human_status=pass` + archive folders | Semantic verification, natural-language captioning, and per-style / per-character training sets |

`raw_scores` is truncated to top24 per category, so it cannot be used to reliably lower thresholds offline; edit `tagger_thresholds.json` and re-run tagging instead.
