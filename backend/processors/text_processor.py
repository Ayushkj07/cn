import re
from typing import List

from backend.processors.pdf_processor import ProcessedDocument

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")


def process_text(filename: str, content: bytes) -> ProcessedDocument:
    """Decode plain text file and preserve line-number references for traceability."""
    decoded = None
    encoding_used = "utf-8"
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            decoded = content.decode(enc)
            encoding_used = enc
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        return ProcessedDocument(
            filename=filename,
            file_ext=".txt",
            mime_type="text/plain",
            extracted_text="",
            error=f"Text file '{filename}' could not be decoded.",
        )

    lines = decoded.splitlines()
    numbered_lines: List[str] = [f"[Line {i}] {line}" for i, line in enumerate(lines, start=1)]
    emails_found = sorted(set(EMAIL_REGEX.findall(decoded)))

    return ProcessedDocument(
        filename=filename,
        file_ext=".txt",
        mime_type="text/plain",
        extracted_text="\n".join(numbered_lines),
        metadata={
            "line_count": len(lines),
            "character_count": len(decoded),
            "encoding": encoding_used,
            "emails_detected": emails_found,
        },
    )
