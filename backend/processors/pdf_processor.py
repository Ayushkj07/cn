import base64
from dataclasses import dataclass, field
from typing import Any, Dict, List

import pymupdf


@dataclass
class ProcessedDocument:
    filename: str
    file_ext: str
    mime_type: str
    extracted_text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    multimodal_parts: List[Dict[str, Any]] = field(default_factory=list)
    error: str | None = None


def process_pdf(filename: str, content: bytes) -> ProcessedDocument:
    """Extract text, tables, and page images (for scanned pages) from a PDF using PyMuPDF."""
    try:
        doc = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        return ProcessedDocument(
            filename=filename,
            file_ext=".pdf",
            mime_type="application/pdf",
            extracted_text="",
            error=f"Failed to parse PDF '{filename}': {exc}",
        )

    pages_text: List[str] = []
    tables_summary: List[Dict[str, Any]] = []
    scanned_pages: List[int] = []
    multimodal_parts: List[Dict[str, Any]] = []

    try:
        page_count = len(doc)
        for idx in range(page_count):
            page = doc.load_page(idx)
            page_num = idx + 1
            raw_text = (page.get_text("text") or "").strip()

            # Extract tables where available in PyMuPDF
            page_tables_text = []
            try:
                tables = page.find_tables()
                if tables and tables.tables:
                    for t_idx, tbl in enumerate(tables.tables, start=1):
                        rows = tbl.extract()
                        if rows:
                            tables_summary.append(
                                {"page": page_num, "table_index": t_idx, "row_count": len(rows)}
                            )
                            formatted_rows = [
                                " | ".join(str(cell or "").strip() for cell in r) for r in rows
                            ]
                            page_tables_text.append(
                                f"[Page {page_num} Table {t_idx}]\n" + "\n".join(formatted_rows)
                            )
            except Exception:
                # Some PDFs lack table vector hints; continue safely with text/pixmap
                pass

            if raw_text:
                section = f"[Page {page_num}]\n{raw_text}"
                if page_tables_text:
                    section += "\n\n" + "\n\n".join(page_tables_text)
                pages_text.append(section)
            else:
                # Likely a scanned page or embedded image; render PNG for multimodal OCR
                scanned_pages.append(page_num)
                if len(multimodal_parts) < 5:  # Cap rendered pages per PDF to keep payload bounded
                    pix = page.get_pixmap(dpi=150)
                    png_bytes = pix.tobytes("png")
                    multimodal_parts.append(
                        {
                            "kind": "image",
                            "mime_type": "image/png",
                            "data_base64": base64.b64encode(png_bytes).decode("ascii"),
                            "label": f"{filename} (Page {page_num} scanned image)",
                        }
                    )
                pages_text.append(
                    f"[Page {page_num}]\n[Scanned page without embedded text layer — attached as page image for multimodal OCR]"
                )
    finally:
        doc.close()

    combined_text = "\n\n".join(pages_text).strip()
    if not combined_text and not multimodal_parts:
        return ProcessedDocument(
            filename=filename,
            file_ext=".pdf",
            mime_type="application/pdf",
            extracted_text="",
            error=f"PDF '{filename}' contains no extractable text or renderable pages.",
        )

    return ProcessedDocument(
        filename=filename,
        file_ext=".pdf",
        mime_type="application/pdf",
        extracted_text=combined_text,
        metadata={
            "page_count": page_count,
            "scanned_pages": scanned_pages,
            "tables_detected": tables_summary,
            "requires_multimodal_ocr": len(scanned_pages) > 0,
        },
        multimodal_parts=multimodal_parts,
    )
