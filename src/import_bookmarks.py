from pathlib import Path
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
BOOKMARKS_FILE = BASE_DIR / "data" / "bookmarks.html"
INBOX_FILE = BASE_DIR / "data" / "inbox_urls.txt"


def main() -> None:
    if not BOOKMARKS_FILE.exists():
        print(f"No bookmarks.html found at {BOOKMARKS_FILE}")
        return

    soup = BeautifulSoup(BOOKMARKS_FILE.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    entries = []
    for anchor in soup.find_all("a", href=True):
        url = anchor["href"].strip()
        if not url.startswith(("http://", "https://")):
            continue
        title = " ".join(anchor.get_text().split())
        entries.append(f"{url} | {title}" if title else url)

    if not entries:
        print("No valid HTTP/HTTPS bookmarks found.")
        return

    INBOX_FILE.parent.mkdir(parents=True, exist_ok=True)
    with INBOX_FILE.open("a", encoding="utf-8") as f:
        f.write("\n".join(entries) + "\n")

    print(f"Imported {len(entries)} bookmark(s) into {INBOX_FILE.name}.")


if __name__ == "__main__":
    main()
