"""Document discovery and text extraction for .txt, .pdf and .docx files."""

from __future__ import annotations

import logging
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from .exceptions import DocumentReadError, UnsupportedFormatError

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".docx"}


def discover_documents(data_dir: Path) -> tuple[list[Path], list[Path]]:
    """Return (supported files, skipped files) in the folder, sorted by name."""
    if not data_dir.is_dir():
        raise DocumentReadError(f"Data folder not found: {data_dir}")
    supported, skipped = [], []
    for path in sorted(data_dir.iterdir()):
        if not path.is_file() or path.name.startswith((".", "~$")):
            continue
        (supported if path.suffix.lower() in SUPPORTED_EXTENSIONS else skipped).append(path)
    return supported, skipped


def _read_txt(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        logger.warning("%s is not valid UTF-8, falling back to latin-1", path.name)
        return raw.decode("latin-1")


def _read_pdf(path: Path) -> str:
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentReadError(f"{path.name}: PDF is password protected")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except DocumentReadError:
        raise
    except Exception as exc:  # pypdf raises many different error types
        raise DocumentReadError(f"{path.name}: cannot parse PDF ({exc})") from exc


def _read_docx(path: Path) -> str:
    try:
        document = Document(str(path))
    except Exception as exc:
        raise DocumentReadError(f"{path.name}: cannot parse DOCX ({exc})") from exc
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


_READERS = {".txt": _read_txt, ".pdf": _read_pdf, ".docx": _read_docx}


def read_document(path: Path, max_chars: int = 20000) -> str:
    """Extract plain text from a supported file; raise DocumentReadError otherwise."""
    suffix = path.suffix.lower()
    reader = _READERS.get(suffix)
    if reader is None:
        raise UnsupportedFormatError(f"{path.name}: unsupported format '{suffix}'")
    try:
        text = reader(path)
    except OSError as exc:
        raise DocumentReadError(f"{path.name}: cannot read file ({exc})") from exc

    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not text:
        raise DocumentReadError(f"{path.name}: no extractable text (empty or scanned document?)")
    if len(text) > max_chars:
        logger.warning("%s is %d chars, truncating to %d", path.name, len(text), max_chars)
        text = text[:max_chars]
    return text
