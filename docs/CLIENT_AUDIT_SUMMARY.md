---
# Client Resource Audit Summary (Sample)

**Scope:** Cleanup, deduplication, health-checking, and topic organization of exported browser bookmarks, raw reference URLs, and unsorted PDF documents.

## Before vs. After Snapshot

| Metric | Raw Input | Cleaned Output |
| :--- | ---: | ---: |
| **Total URLs / Bookmarks** | 342 | 218 unique, live entries |
| **Duplicates Removed** | — | 86 (exact, tracking-param, and canonical matches) |
| **Broken / Unreachable Flagged** | — | 38 (isolated for removal or replacement) |
| **Unsorted PDFs Routed** | 47 | 47 sorted into topic folders |

## Deliverables Provided

1. **`links.csv`** — Cleaned, deduplicated master table tagged with `url`, `title`, `topic`, `purpose`, `status`, `http_code`, `note`, and `added_at`.
2. **`pdf_library/`** — Topic-organized folder structure containing all processed PDFs with safe duplicate-filename handling.
3. **`REPORT.md`** — Breakdown of resources by topic, purpose, and status, plus a clear prune list for broken or stale (`>21 days` unreviewed) links.
4. **`config/rules.yaml`** — Custom keyword mapping so future inbox batches can be sorted consistently with one command.

## Recommended Next Actions

* **Prune flagged dead links:** Run `python src/filter_links.py --prune --dry-run` to review the 38 broken/unreachable entries, then prune them from the active library.
* **Review uncategorized items:** Check any rows labeled `uncategorized` or `review` and refine keywords in `config/rules.yaml` for higher match accuracy.
* **Maintain a weekly 10-minute triage:** Drop new links into `data/inbox_urls.txt` and PDFs into `data/pdf_inbox/` during the week, then run the pipeline once to keep the library clean.