import csv
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
CSV_FILE = BASE_DIR / "data" / "links.csv"
RULES_FILE = BASE_DIR / "config" / "rules.yaml"
REPORT_FILE = BASE_DIR / "REPORT.md"


def main() -> None:
    if not CSV_FILE.exists():
        print("No links.csv found yet.")
        return

    rules = {}
    if RULES_FILE.exists():
        with RULES_FILE.open("r", encoding="utf-8") as f:
            rules = yaml.safe_load(f) or {}

    defaults = rules.get("defaults") or {}
    stale_days = defaults.get("stale_days", 21)

    with CSV_FILE.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    today = datetime.now(timezone.utc).date()
    topic_counts = Counter(r["topic"] for r in rows)
    purpose_counts = Counter(r["purpose"] for r in rows)
    status_counts = Counter(r["status"] for r in rows)

    broken = [r for r in rows if r["status"] in ("broken", "unreachable")]
    stale = []
    for r in rows:
        if r["status"] == "ready" and r.get("added_at"):
            added = datetime.strptime(r["added_at"], "%Y-%m-%d").date()
            if (today - added).days >= stale_days:
                stale.append(r)

    lines = [
        "# Resource Triage & Audit Report",
        "",
        f"- **Total Links:** {len(rows)}",
        f"- **Broken / Unreachable:** {len(broken)}",
        f"- **Stale Ready Links (>{stale_days} days unreviewed):** {len(stale)}",
        "",
        "## Breakdown by Topic",
        "",
        "| Topic | Count |",
        "| :--- | ---: |",
    ]
    for k, v in topic_counts.most_common():
        lines.append(f"| {k} | {v} |")

    lines.extend(["", "## Breakdown by Purpose", "", "| Purpose | Count |", "| :--- | ---: |"])
    for k, v in purpose_counts.most_common():
        lines.append(f"| {k} | {v} |")

    lines.extend(["", "## Breakdown by Status", "", "| Status | Count |", "| :--- | ---: |"])
    for k, v in status_counts.most_common():
        lines.append(f"| {k} | {v} |")

    if broken:
        lines.extend(["", "## Broken / Unreachable Links (Prune Candidates)", ""])
        for r in broken:
            lines.append(f"- `{r['http_code']}` {r['url']} ({r['topic']})")

    if stale:
        lines.extend(["", "## Stale Links (Decide: Use or Delete)", ""])
        for r in stale:
            lines.append(f"- [{r['title']}]({r['url']}) — added `{r['added_at']}` ({r['topic']} / {r['purpose']})")

    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated {REPORT_FILE.name} for {len(rows)} links.")


if __name__ == "__main__":
    main()
