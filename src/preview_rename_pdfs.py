import re
from pathlib import Path
from pypdf import PdfReader

INBOX_DIR = Path("data/pdf_inbox")
SKIP_PREFIXES = (
    "chapter ",
    "contents",
    "table of contents",
    "copyright",
    "all rights reserved",
    "untitled",
    "microsoft word",
)


def clean_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", name)
    cleaned = re.sub(r"[_\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rsplit(" ", 1)[0].strip(" .")
    return cleaned or "untitled_pdf"


def guess_title(pdf_path: Path) -> str:
    fallback = clean_filename(pdf_path.stem)
    try:
        reader = PdfReader(str(pdf_path))
    except Exception:
        return fallback

    if reader.metadata and reader.metadata.title:
        meta_title = clean_filename(str(reader.metadata.title))
        if len(meta_title) > 3 and not meta_title.lower().startswith(SKIP_PREFIXES):
            return meta_title

    for page in reader.pages[:2]:
        text = page.extract_text() or ""
        for raw_line in text.splitlines():
            line = clean_filename(raw_line)
            if len(line) < 4 or len(line) > 100:
                continue
            if line.lower().startswith(SKIP_PREFIXES):
                continue
            return line

    return fallback


def main() -> None:
    if not INBOX_DIR.exists():
        print("Folder data\\pdf_inbox does not exist yet.")
        return

    pdfs = sorted(INBOX_DIR.glob("*.pdf"))
    if not pdfs:
        print("No PDFs found in data\\pdf_inbox.")
        return

    for pdf in pdfs:
        suggested = guess_title(pdf)
        print(f"{pdf.name}  -->  {suggested}.pdf")


if __name__ == "__main__":
    main()