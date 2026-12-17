import argparse
import hashlib
import re
import shutil
from pathlib import Path
from pypdf import PdfReader
import yaml

DEFAULT_INBOX = Path("data/pdf_inbox")
DEFAULT_REVIEW = Path("data/pdf_needs_review")
DEFAULT_LIBRARY = Path("data/pdf_library")
DEFAULT_RULES = Path("config/rules.yaml")

SKIP_PREFIXES = (
    "chapter ",
    "contents",
    "table of contents",
    "copyright",
    "all rights reserved",
    "untitled",
    "microsoft word",
)


def load_rules(rules_path: Path) -> tuple[dict[str, list[str]], str]:
    if not rules_path.exists():
        return {}, "uncategorized"
    with rules_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    raw_topics = data.get("topics") or {}
    topics: dict[str, list[str]] = {}
    if isinstance(raw_topics, dict):
        for topic, kws in raw_topics.items():
            if isinstance(kws, list):
                topics[str(topic)] = [str(k).lower() for k in kws if k is not None]
    defaults = data.get("defaults") or {}
    fallback = str(defaults.get("topic") or "uncategorized")
    return topics, fallback


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute a SHA-256 fingerprint of a file's exact bytes."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def collect_pdfs_for_dedup(inbox_dir: Path, library_dir: Path) -> list[Path]:
    """Gather PDFs from inbox and all existing subfolders under library."""
    files: list[Path] = []
    if inbox_dir.exists():
        files.extend(sorted(inbox_dir.glob("*.pdf")))
    if library_dir.exists():
        files.extend(sorted(library_dir.rglob("*.pdf")))

    seen: set[Path] = set()
    unique_files: list[Path] = []
    for p in files:
        resolved = p.resolve()
        if resolved not in seen and p.is_file():
            seen.add(resolved)
            unique_files.append(p)
    return unique_files


def deduplicate_across_folders(
    inbox_dir: Path,
    library_dir: Path,
    delete_extras: bool = False,
) -> None:
    """Detect byte-for-byte identical PDFs across inbox and library subfolders."""
    candidates = collect_pdfs_for_dedup(inbox_dir, library_dir)
    if not candidates:
        return

    by_hash: dict[str, list[Path]] = {}
    for pdf in candidates:
        try:
            digest = file_sha256(pdf)
        except Exception as exc:
            print(f"[HASH SKIP] {pdf} ({type(exc).__name__})")
            continue
        by_hash.setdefault(digest, []).append(pdf)

    dup_groups = [group for group in by_hash.values() if len(group) > 1]
    if not dup_groups:
        print("[DUPLICATES] No exact byte-for-byte duplicates found across inbox and library.")
        return

    lib_resolved = library_dir.resolve()
    for idx, group in enumerate(dup_groups, start=1):
        in_lib = [p for p in group if lib_resolved in p.resolve().parents]
        keeper = in_lib[0] if in_lib else group[0]
        extras = [p for p in group if p.resolve() != keeper.resolve()]

        print(f"[DUPLICATES] Group {idx}: keeping '{keeper}'")
        for extra in extras:
            if delete_extras:
                extra.unlink()
                print(f"  [DELETED] {extra}")
            else:
                print(f"  [WOULD DELETE] {extra} (pass --delete-duplicates to remove)")


def sanitize_name(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", name)
    cleaned = re.sub(r"[_\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rsplit(" ", 1)[0].strip(" .")
    return cleaned or "untitled_pdf"


def is_name_relevant(stem: str) -> bool:
    """Return True if the current filename stem already looks readable and meaningful."""
    s = stem.strip()
    if len(s) < 4:
        return False

    lower = s.lower()
    if lower.startswith(("doc", "scan", "img", "untitled", "page", "file", "download", "new doc")):
        return False

    letters = [ch for ch in s if ch.isalpha()]
    if len(letters) < 4:
        return False

    tokens = re.split(r"[_\-\s]+", s)
    if len(tokens) >= 3:
        long_alnum = [t for t in tokens if len(t) >= 10 and re.fullmatch(r"[A-Za-z0-9]+", t)]
        if len(long_alnum) >= 2:
            return False

    words = re.findall(r"[A-Za-z]{3,}", s)
    return len(words) >= 2


def extract_reader_and_text(pdf_path: Path) -> tuple[bool, str, str]:
    """
    Returns (is_ok, reason, sample_text).
    If password-protected or unreadable, is_ok is False.
    """
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        return False, f"unreadable ({type(exc).__name__})", ""

    if reader.is_encrypted:
        try:
            unlocked = reader.decrypt("")
            if not unlocked:
                return False, "password-protected", ""
        except Exception as exc:
            return False, f"encrypted-error ({type(exc).__name__})", ""

    chunks: list[str] = []
    try:
        for page in reader.pages[:3]:
            txt = page.extract_text() or ""
            if txt.strip():
                chunks.append(txt)
    except Exception as exc:
        return False, f"corrupt-content ({type(exc).__name__})", ""

    return True, "ok", "\n".join(chunks)


def guess_better_title(pdf_path: Path, sample_text: str) -> str | None:
    try:
        reader = PdfReader(str(pdf_path))
        if reader.is_encrypted:
            reader.decrypt("")
        if reader.metadata and reader.metadata.title:
            candidate = sanitize_name(str(reader.metadata.title))
            if len(candidate) >= 4 and not candidate.lower().startswith(SKIP_PREFIXES):
                return candidate
    except Exception:
        pass

    for raw_line in sample_text.splitlines():
        line = sanitize_name(raw_line)
        if len(line) < 4 or len(line) > 100:
            continue
        if line.lower().startswith(SKIP_PREFIXES):
            continue
        if re.fullmatch(r"[\d\s.\-/]+", line):
            continue
        return line

    return None


def unique_dest_path(target_dir: Path, filename: str) -> Path:
    candidate = target_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 1
    while True:
        alt = target_dir / f"{stem}_{counter}{suffix}"
        if not alt.exists():
            return alt
        counter += 1


COMBINED_TOPICS: dict[frozenset[str], str] = {
    frozenset({"python-automation", "data-engineering"}): "python-data-analysis",
    frozenset({"math-foundations", "ai-llms"}): "ai-ml-foundations",
}


def detect_topic(
    text: str,
    topics: dict[str, list[str]],
    fallback: str,
    min_strong_hits: int = 2,
    combined_topics: dict[frozenset[str], str] | None = None,
) -> str:
    lowered = text.lower()
    scores: dict[str, int] = {}

    for topic, keywords in topics.items():
        scores[topic] = sum(lowered.count(kw) for kw in keywords if kw)

    strong_topics = [topic for topic, score in scores.items() if score >= min_strong_hits]
    if len(strong_topics) >= 2 and combined_topics:
        top_two = sorted(strong_topics, key=lambda t: scores[t], reverse=True)[:2]
        matched_folder = combined_topics.get(frozenset(top_two))
        if matched_folder:
            return matched_folder

    best_topic = fallback
    best_score = 0
    for topic, score in scores.items():
        if score > best_score:
            best_score = score
            best_topic = topic

    return best_topic


def run_pipeline(
    inbox_dir: Path,
    review_dir: Path,
    library_dir: Path,
    rules_path: Path,
    delete_duplicates: bool = False,
    dry_run: bool = False,
) -> None:
    inbox_dir.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        review_dir.mkdir(parents=True, exist_ok=True)
        library_dir.mkdir(parents=True, exist_ok=True)

    # Step 0: Scan inbox and all library subfolders for exact byte-for-byte duplicates
    deduplicate_across_folders(
        inbox_dir=inbox_dir,
        library_dir=library_dir,
        delete_extras=delete_duplicates and not dry_run,
    )

    pdfs = sorted(inbox_dir.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs remaining in {inbox_dir}.")
        return

    topics, fallback_topic = load_rules(rules_path)

    for pdf in pdfs:
        if not pdf.exists():
            continue

        # Step 1: Beginning check — separate password-locked or unreadable PDFs
        ok, reason, sample_text = extract_reader_and_text(pdf)
        if not ok:
            dest = unique_dest_path(review_dir, pdf.name)
            print(f"[REVIEW] {pdf.name} -> {dest} ({reason})")
            if not dry_run:
                shutil.move(str(pdf), str(dest))
            continue

        # Step 2: Naming — keep current name if already relevant; rename only if not
        current_name = pdf.name
        if is_name_relevant(pdf.stem):
            print(f"[KEEP NAME] {current_name}")
        else:
            better = guess_better_title(pdf, sample_text)
            if better:
                new_name = f"{better}.pdf"
                if new_name.lower() != current_name.lower():
                    renamed_path = unique_dest_path(inbox_dir, new_name)
                    print(f"[RENAME] {current_name} -> {renamed_path.name}")
                    if not dry_run:
                        pdf.rename(renamed_path)
                        pdf = renamed_path
                else:
                    print(f"[KEEP NAME] {current_name}")
            else:
                print(f"[KEEP NAME] {current_name} (no clearer title found)")

        # Step 3: Organising — match against rules and move into topic folder
        combined_text = f"{pdf.stem.replace('_', ' ')} {sample_text}"
        topic = detect_topic(
            combined_text,
            topics,
            fallback_topic,
            min_strong_hits=2,
            combined_topics=COMBINED_TOPICS,
        )
        topic_dir = library_dir / topic
        if not dry_run:
            topic_dir.mkdir(parents=True, exist_ok=True)
        final_dest = unique_dest_path(topic_dir, pdf.name)
        print(f"[ORGANIZE] {pdf.name} -> {final_dest} [topic: {topic}]")
        if not dry_run:
            shutil.move(str(pdf), str(final_dest))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Deduplicate exact PDFs across inbox and library, quarantine locked/unreadable files, rename irrelevant names, and organize by topic."
    )
    parser.add_argument("--inbox", type=Path, default=DEFAULT_INBOX)
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW)
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument(
        "--delete-duplicates",
        action="store_true",
        help="Delete extra byte-for-byte identical PDFs (preferring the copy already in library if present)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview actions without deleting, moving, or renaming files",
    )
    args = parser.parse_args()

    run_pipeline(
        inbox_dir=args.inbox,
        review_dir=args.review,
        library_dir=args.library,
        rules_path=args.rules,
        delete_duplicates=args.delete_duplicates,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()