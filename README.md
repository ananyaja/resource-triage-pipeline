# Resource Triage Pipeline

[![Python](https://img.shields.io/badge/Python-3.15-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Pipeline](https://img.shields.io/badge/Pipeline-PDF%20%2B%20Links-2EA44F)](#usage)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Built with Gemini](https://img.shields.io/badge/Assisted%20by-Gemini-4285F4)](#credits)

A modular Python CLI pipeline that captures raw links, browser bookmarks, and PDFs without immediate sorting friction, enriches and classifies them into a structured CSV (`url`, `title`, `topic`, `purpose`, `status`, `http_code`, `note`, `added_at`), deduplicates and routes PDFs into topic and combined-topic folders, and surfaces broken, stale, or archived items for deliberate pruning.

## Why This Exists

Collecting links, bookmarks, and PDFs without a clear review gate turns useful references into unsearchable clutter—leading to hours lost hunting for sources or mass deletions of items that were never evaluated.

- **Separates capture from organization:** Drop raw URLs and PDFs into lightweight inboxes first, then process them in focused batches.
- **Turns unstructured saves into queryable data:** Strips tracking parameters, checks HTTP reachability, resolves canonical URLs, extracts page titles and meta descriptions, and tags `topic` and `purpose` automatically.
- **Handles real-world PDF clutter safely:** Detects exact byte-for-byte duplicates across `pdf_inbox/` and `pdf_library/` via SHA-256, quarantines password-protected or unreadable PDFs, renames only irrelevant filenames, and supports explicit combined-topic folders.
- **Supports the full lifecycle:** Query slices, mark items `done` or `archived`, attach takeaway notes, and safely prune dead weight with `--dry-run` previews.
- **Reusable for client audits:** Swapping domain keywords in `config/rules.yaml` lets the same engine clean up a client's bookmark export, link sheet, or unsorted PDF folder.

## Repository Structure

```text
resource-triage-pipeline/
├── config/
│   └── rules.yaml                 # Topic keywords, purpose tags, defaults, and staleness threshold
├── data/
│   ├── bookmarks.html             # Optional browser bookmark export (input)
│   ├── inbox_urls.txt             # Quick raw link drop zone (cleared after ingestion)
│   ├── links.csv                  # Canonical structured link store
│   ├── pdf_inbox/                 # Unsorted PDFs waiting to be processed
│   ├── pdf_library/               # Organized PDFs grouped into <topic>/ and combined-topic folders
│   └── pdf_needs_review/          # Quarantined password-protected or unreadable PDFs
├── src/
│   ├── __init__.py
│   ├── import_bookmarks.py        # Extracts HTTP/HTTPS links from bookmarks.html into inbox_urls.txt
│   ├── ingest_links.py            # Normalizes, deduplicates, fetches metadata, classifies, and logs URLs
│   ├── organize_pdfs.py           # Legacy/simple PDF topic sorter (kept for reference if needed)
│   ├── triage_pdfs_pipeline.py    # Unified PDF pipeline: SHA-256 dedup, quarantine, smart rename, topic sort
│   ├── filter_links.py            # Queries, updates, exports, and safely prunes links.csv
│   └── audit_report.py            # Generates REPORT.md with counts, broken links, and stale items
├── .gitignore                     # Ignores venvs and Python cache files
├── LICENSE                        # MIT License
├── requirements.txt               # Python dependencies
└── README.md                      # Project documentation
```

## Setup

```shell
cd resource-triage-pipeline
pip install -r requirements.txt
```

## Usage

### 1. Capture Raw Inputs

- Paste raw URLs (one per line, optional `| note`) into `data/inbox_urls.txt`, or export browser bookmarks to `data/bookmarks.html`.
- Drop unsorted `.pdf` files into `data/pdf_inbox/`.

### 2. Run the Link Pipeline

```shell
python src/import_bookmarks.py
python src/ingest_links.py
python src/audit_report.py
```

### 3. Run the PDF Triage Pipeline (`src/triage_pdfs_pipeline.py`)

Runs in order: **(0)** SHA-256 exact duplicate check across `data/pdf_inbox/` and all subfolders under `data/pdf_library/` (prefers keeping the library copy if one exists), **(1)** quarantine password-locked or unreadable PDFs to `data/pdf_needs_review/`, **(2)** conditionally rename files only when the current filename is not already relevant, and **(3)** organize readable PDFs into topic folders defined in `config/rules.yaml` or explicit `COMBINED_TOPICS` folders when two topics both meet `min_strong_hits`.

```powershell
# Preview all actions without deleting, moving, or renaming files
py -3.15 src\triage_pdfs_pipeline.py --dry-run

# Run live (quarantine, rename, and organize without deleting duplicates)
py -3.15 src\triage_pdfs_pipeline.py

# Run live and delete extra byte-for-byte duplicate PDFs
py -3.15 src\triage_pdfs_pipeline.py --delete-duplicates
```

#### Inspect Organized PDF Folders (PowerShell)

```powershell
# List all topic and combined-topic folders in data\pdf_library
Get-ChildItem data\pdf_library -Directory | Select-Object Name

# List PDFs and sizes inside a specific folder
Get-ChildItem "data\pdf_library\python-data-analysis" -Filter *.pdf | Select-Object Name, Length
```

### 4. Query, Update, Export, and Prune Links

```shell
# Search by topic, purpose, status, or keyword
python src/filter_links.py --topic data-engineering --purpose reference
python src/filter_links.py --query partitioning --limit 10

# Export a clean slice for a project or client handoff
python src/filter_links.py --topic python-automation --status ready --export data/python_ready.csv

# Mark processed links as done or archived (preview with --dry-run first)
python src/filter_links.py --query "partitioning" --set-status done --set-note "reviewed rules" --dry-run
python src/filter_links.py --query "pathlib" --set-note "useful for PDF routing" --append-note

# Safely prune broken, unreachable, or archived rows
python src/filter_links.py --prune --dry-run
python src/filter_links.py --prune
```

## CSV Schema (`data/links.csv`)

| **Column** | **Description** |
| --- | --- |
| `url` | Normalized URL with common tracking parameters (`utm_*`, `fbclid`, `gclid`, `ref`), fragments, and duplicate canonical variants collapsed |
| `title` | Extracted HTML `<title>` (or `(no title)` if unavailable) |
| `topic` | Matched topic bucket from `config/rules.yaml` (defaults to `uncategorized`) |
| `purpose` | Matched intent tag (`learn`, `build`, `reference`, or default `review`) |
| `status` | Lifecycle state (`ready`, `broken`, `unreachable`, `done`, `archived`) |
| `http_code` | HTTP response code returned during fetch (`0` if unreachable) |
| `note` | Optional context note captured at import or updated later via CLI |
| `added_at` | UTC date (`YYYY-MM-DD`) the link was added |

## Practical Notes

- **Lightweight enrichment:** Uses `requests` and `BeautifulSoup` with short timeouts to pull titles, meta descriptions (`description` / `og:description`), and canonical URLs without heavy crawling.
- **Best-effort classification:** Keyword rules handle routine first-pass sorting; use `--set-status` and `--set-note` for links or edit `config/rules.yaml` and `COMBINED_TOPICS` in `src/triage_pdfs_pipeline.py` for PDFs to refine edge cases.
- **Safe deletion:** Exact byte-for-byte PDF duplicates are only reported unless you explicitly pass `--delete-duplicates` without `--dry-run`.
- **Client handoff isolation:** Run each client audit in its own working copy with custom `config/rules.yaml` rules and deliver the cleaned `links.csv`, organized `pdf_library/`, and `REPORT.md`.

## License

This project is licensed under the [MIT License](LICENSE).

## Credits

- Developed by **Ananyaja Debadipta**.
- Pipeline architecture, SHA-256 cross-folder deduplication logic, conditional PDF renaming, combined-topic routing in `src/triage_pdfs_pipeline.py`, and documentation drafted with assistance from **Gemini**.