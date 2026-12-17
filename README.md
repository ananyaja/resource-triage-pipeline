# Resource Triage Pipeline

A modular Python CLI pipeline to capture raw links, bookmarks, and PDFs without immediate sorting friction, enrich and classify them into a structured CSV (`url`, `title`, `topic`, `purpose`, `status`, `http_code`, `note`, `added_at`), route PDFs into topic folders, and surface broken or stale items for pruning.

## Setup

```bash
cd resource-triage-pipeline
pip install -r requirements.txt
```

## Usage

1. Paste raw URLs (optional `| note` per line) into `data/inbox_urls.txt` or export browser bookmarks to `data/bookmarks.html`.
2. Drop unsorted PDFs into `data/pdf_inbox/`.
3. Run the scripts:

Bash

```shell
python src/import_bookmarks.py
python src/ingest_links.py
python src/organize_pdfs.py
python src/filter_links.py --topic data-engineering
python src/audit_report.py
```

