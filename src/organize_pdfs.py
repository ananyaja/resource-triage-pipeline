import shutil
from pathlib import Path

import yaml
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
PDF_INBOX = BASE_DIR / "data" / "pdf_inbox"
PDF_LIBRARY = BASE_DIR / "data" / "pdf_library"
RULES_FILE = BASE_DIR / "config" / "rules.yaml"


def load_rules() -> dict:
    if not RULES_FILE.exists():
        return {}
    with RULES_FILE.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def extract_sample_text(pdf_path: Path, max_pages: int = 3) -> str:
    try:
        reader = PdfReader(str(pdf_path))
        chunks = [pdf_path.stem.replace("_", " ").replace("-", " ")]
        for page in reader.pages[:max_pages]:
            text = page.extract_text() or ""
            chunks.append(text)
        return " ".join(chunks)
    except Exception:
        return pdf_path.stem


def detect_topic(text: str, topics: dict, fallback: str) -> str:
    if not isinstance(topics, dict) or not topics:
        return fallback
    lowered = text.lower()
    best_topic = fallback
    best_score = 0
    for topic, keywords in topics.items():
        if not isinstance(keywords, list):
            continue
        score = sum(lowered.count(str(kw).lower()) for kw in keywords if kw is not None)
        if score > best_score:
            best_score = score
            best_topic = topic
    return best_topic


def safe_destination(folder: Path, filename: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    counter = 1
    while target.exists():
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        target = folder / f"{stem}_{counter}{suffix}"
        counter += 1
    return target


def main() -> None:
    PDF_INBOX.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(PDF_INBOX.glob("*.pdf"))
    if not pdfs:
        print("No PDFs in pdf_inbox.")
        return

    rules = load_rules()
    topics = rules.get("topics") or {}
    defaults = rules.get("defaults") or {}
    default_topic = defaults.get("topic", "uncategorized")

    moved = 0

    for pdf_path in pdfs:
        sample = extract_sample_text(pdf_path)
        topic = detect_topic(sample, topics, default_topic)
        dest = safe_destination(PDF_LIBRARY / topic, pdf_path.name)
        shutil.move(str(pdf_path), str(dest))
        print(f"Moved: {pdf_path.name} -> {topic}/")
        moved += 1

    print(f"Organized {moved} PDF(s).")


if __name__ == "__main__":
    main()
