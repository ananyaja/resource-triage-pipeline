import csv
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import requests
import yaml
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
INBOX_FILE = BASE_DIR / "data" / "inbox_urls.txt"
CSV_FILE = BASE_DIR / "data" / "links.csv"
RULES_FILE = BASE_DIR / "config" / "rules.yaml"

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


def load_rules() -> dict:
    if not RULES_FILE.exists():
        return {}
    with RULES_FILE.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def normalize_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if not parsed.scheme:
        parsed = urlparse("https://" + raw_url.strip())
    clean_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query)
        if not k.lower().startswith(("utm_", "fbclid", "gclid", "ref"))
    ]
    normalized = parsed._replace(
        netloc=parsed.netloc.lower(),
        query=urlencode(clean_query),
        fragment="",
    )
    return urlunparse(normalized).rstrip("/")


def extract_meta_description(soup: BeautifulSoup) -> str:
    for attrs in (
        {"name": re.compile(r"^description$", re.I)},
        {"property": re.compile(r"^og:description$", re.I)},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            cleaned = re.sub(r"\s+", " ", tag["content"].strip())
            if cleaned:
                return cleaned[:300]
    return ""


def extract_canonical_url(soup: BeautifulSoup, base_url: str) -> str:
    link_tag = soup.find(
        "link",
        rel=lambda val: val
        and "canonical" in [v.lower() for v in (val if isinstance(val, list) else [val])],
    )
    if link_tag and link_tag.get("href"):
        resolved = urljoin(base_url, link_tag["href"].strip())
        if resolved.startswith(("http://", "https://")):
            return normalize_url(resolved)
    return ""


def fetch_metadata(url: str, timeout: int = 8) -> dict[str, str | int]:
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "ResourceTriageBot/1.0"},
        )
        code = resp.status_code
        if code >= 400:
            return {
                "title": "",
                "description": "",
                "canonical_url": "",
                "status": "broken",
                "http_code": code,
            }

        final_url = resp.url or url
        soup = BeautifulSoup(resp.text, "html.parser")

        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        title = re.sub(r"\s+", " ", title)[:160]
        description = extract_meta_description(soup)
        canonical_url = extract_canonical_url(soup, final_url)

        return {
            "title": title,
            "description": description,
            "canonical_url": canonical_url,
            "status": "ready",
            "http_code": code,
        }
    except requests.RequestException:
        return {
            "title": "",
            "description": "",
            "canonical_url": "",
            "status": "unreachable",
            "http_code": 0,
        }


def classify(text: str, mapping: dict[str, list[str]], fallback: str) -> str:
    if not mapping:
        return fallback
    lowered = text.lower()
    best_label = fallback
    best_hits = 0
    for label, keywords in mapping.items():
        if not keywords:
            continue
        hits = sum(1 for kw in keywords if str(kw).lower() in lowered)
        if hits > best_hits:
            best_hits = hits
            best_label = label
    return best_label


def load_existing_urls() -> set[str]:
    if not CSV_FILE.exists():
        return set()
    with CSV_FILE.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return {normalize_url(row["url"]) for row in reader if row.get("url")}


def main() -> None:
    if not INBOX_FILE.exists():
        print("No inbox_urls.txt found.")
        return

    lines = [
        line.strip()
        for line in INBOX_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not lines:
        print("Inbox is empty.")
        return

    rules = load_rules()
    topics = rules.get("topics") or {}
    purposes = rules.get("purposes") or {}
    defaults = rules.get("defaults") or {}

    default_topic = defaults.get("topic", "uncategorized")
    default_purpose = defaults.get("purpose", "review")

    existing_urls = load_existing_urls()
    file_exists = CSV_FILE.exists() and CSV_FILE.stat().st_size > 0
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    added = 0
    skipped = 0

    with CSV_FILE.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if not file_exists:
            writer.writeheader()

        for line in lines:
            parts = [p.strip() for p in line.split("|", 1)]
            raw_url = parts[0]
            note = parts[1] if len(parts) > 1 else ""
            url = normalize_url(raw_url)

            if url in existing_urls:
                skipped += 1
                continue

            meta = fetch_metadata(url)
            canonical = str(meta["canonical_url"])
            effective_url = canonical or url

            if effective_url in existing_urls:
                skipped += 1
                continue

            title = str(meta["title"])
            description = str(meta["description"])
            search_blob = f"{effective_url} {title} {description} {note}"

            topic = classify(search_blob, topics, default_topic)
            purpose = classify(search_blob, purposes, default_purpose)

            writer.writerow(
                {
                    "url": effective_url,
                    "title": title or "(no title)",
                    "topic": topic,
                    "purpose": purpose,
                    "status": meta["status"],
                    "http_code": meta["http_code"],
                    "note": note,
                    "added_at": now_iso,
                }
            )
            existing_urls.add(url)
            existing_urls.add(effective_url)
            added += 1

    INBOX_FILE.write_text("", encoding="utf-8")
    print(f"Processed inbox: {added} added, {skipped} duplicates skipped.")


if __name__ == "__main__":
    main()
