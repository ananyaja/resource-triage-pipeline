import argparse
import csv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = BASE_DIR / "data" / "links.csv"
CSV_HEADERS = [
    "url",
    "title",
    "topic",
    "purpose",
    "status",
    "http_code",
    "note",
    "added_at",
]
DEFAULT_PRUNE_STATUSES = {"broken", "unreachable", "archived"}


def load_rows(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save_all_rows(rows: list[dict[str, str]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def matches_filter(
    row: dict[str, str],
    topic: str | None,
    purpose: str | None,
    status: str | None,
    query: str | None,
) -> bool:
    if topic and row.get("topic", "").lower() != topic.lower():
        return False
    if purpose and row.get("purpose", "").lower() != purpose.lower():
        return False
    if status and row.get("status", "").lower() != status.lower():
        return False
    if query:
        q = query.lower()
        haystack = " ".join(
            [
                row.get("title", ""),
                row.get("url", ""),
                row.get("topic", ""),
                row.get("purpose", ""),
                row.get("note", ""),
            ]
        ).lower()
        if q not in haystack:
            return False
    return True


def print_results(rows: list[dict[str, str]], limit: int | None) -> None:
    if limit is not None:
        rows = rows[:limit]

    if not rows:
        print("No matching links found.")
        return

    print(f"Found {len(rows)} matching link(s):\n")
    for idx, r in enumerate(rows, start=1):
        title = r.get("title") or "(no title)"
        url = r.get("url", "")
        topic = r.get("topic", "uncategorized")
        purpose = r.get("purpose", "review")
        status = r.get("status", "")
        added = r.get("added_at", "")
        note = r.get("note", "")

        print(f"{idx}. [{topic} | {purpose} | {status}] {title}")
        print(f"   URL:   {url}")
        meta = []
        if added:
            meta.append(f"Added: {added}")
        if note:
            meta.append(f"Note: {note}")
        if meta:
            print(f"   {' — '.join(meta)}")


def save_csv(rows: list[dict[str, str]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nExported {len(rows)} row(s) to {out_path}")


def apply_updates(
    all_rows: list[dict[str, str]],
    matched_ids: set[int],
    new_status: str | None,
    new_note: str | None,
    append_note: bool,
    dry_run: bool,
) -> int:
    updated_count = 0
    for idx, row in enumerate(all_rows):
        if idx not in matched_ids:
            continue

        row_changed = False
        if new_status is not None and row.get("status") != new_status:
            row["status"] = new_status
            row_changed = True

        if new_note is not None:
            existing_note = row.get("note", "").strip()
            if append_note and existing_note:
                combined = f"{existing_note} | {new_note.strip()}"
            else:
                combined = new_note.strip()
            if row.get("note") != combined:
                row["note"] = combined
                row_changed = True

        if row_changed:
            updated_count += 1

    if not dry_run and updated_count > 0:
        save_all_rows(all_rows, CSV_FILE)

    return updated_count


def prune_rows(
    all_rows: list[dict[str, str]],
    candidate_ids: set[int],
    prune_statuses: set[str],
    dry_run: bool,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    to_remove: list[dict[str, str]] = []
    remaining: list[dict[str, str]] = []

    for idx, row in enumerate(all_rows):
        row_status = row.get("status", "").strip().lower()
        if idx in candidate_ids and row_status in prune_statuses:
            to_remove.append(row)
        else:
            remaining.append(row)

    if not dry_run and to_remove:
        save_all_rows(remaining, CSV_FILE)

    return to_remove, remaining


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Query, update, or prune links.csv by topic, purpose, status, or keyword."
    )
    parser.add_argument("--topic", help="Exact topic match (e.g., data-engineering)")
    parser.add_argument("--purpose", help="Exact purpose match (e.g., learn, build, reference)")
    parser.add_argument("--status", help="Exact current status match (e.g., ready, broken, done, archived)")
    parser.add_argument("--query", "-q", help="Case-insensitive keyword across title, URL, topic, purpose, note")
    parser.add_argument("--limit", "-n", type=int, help="Maximum number of results to display")
    parser.add_argument("--export", type=Path, help="Optional output CSV path for filtered results")
    parser.add_argument("--set-status", help="Update status on matched links (e.g., done, archived, ready)")
    parser.add_argument("--set-note", help="Set or append note text on matched links")
    parser.add_argument(
        "--append-note",
        action="store_true",
        help="Append --set-note after existing note text instead of replacing it",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove matched links whose status is broken, unreachable, or archived (or in --prune-statuses)",
    )
    parser.add_argument(
        "--prune-statuses",
        nargs="+",
        default=sorted(DEFAULT_PRUNE_STATUSES),
        help="Statuses eligible for --prune (default: archived broken unreachable)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview updates or removals without modifying links.csv",
    )
    args = parser.parse_args()

    rows = load_rows(CSV_FILE)
    if not rows:
        print(f"No data found in {CSV_FILE}. Run ingest_links.py first.")
        return

    matched_indices = [
        idx
        for idx, r in enumerate(rows)
        if matches_filter(r, args.topic, args.purpose, args.status, args.query)
    ]
    filtered = [rows[i] for i in matched_indices]

    if args.prune:
        target_statuses = {s.strip().lower() for s in args.prune_statuses if s.strip()}
        removed, remaining = prune_rows(
            all_rows=rows,
            candidate_ids=set(matched_indices),
            prune_statuses=target_statuses,
            dry_run=args.dry_run,
        )
        if not removed:
            print("No matching links eligible for pruning.")
            return

        action_word = "[DRY RUN] Would remove" if args.dry_run else "Removed"
        print(f"{action_word} {len(removed)} link(s); {len(remaining)} link(s) remain:\n")
        print_results(removed, args.limit)
        return

    if args.set_status is not None or args.set_note is not None:
        if not filtered:
            print("No matching links found to update.")
            return

        updated = apply_updates(
            all_rows=rows,
            matched_ids=set(matched_indices),
            new_status=args.set_status,
            new_note=args.set_note,
            append_note=args.append_note,
            dry_run=args.dry_run,
        )
        mode_label = "[DRY RUN] Would update" if args.dry_run else "Updated"
        print(f"{mode_label} {updated} of {len(filtered)} matched link(s):\n")
        print_results([rows[i] for i in matched_indices], args.limit)
        return

    print_results(filtered, args.limit)

    if args.export:
        target = args.export if args.export.is_absolute() else BASE_DIR / args.export
        save_csv(filtered, target)


if __name__ == "__main__":
    main()
