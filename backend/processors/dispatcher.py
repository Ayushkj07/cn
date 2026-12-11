from backend.processors.audio_processor import process_audio
from backend.processors.csv_processor import process_csv
from backend.processors.excel_processor import process_excel
from backend.processors.image_processor import process_image
from backend.processors.pdf_processor import ProcessedDocument, process_pdf
from backend.processors.text_processor import process_text


def process_file_bytes(
    filename: str,
    file_ext: str,
    mime_type: str,
    content: bytes,
) -> ProcessedDocument:
    """Dispatch uploaded file bytes to the appropriate real document processor."""
    ext = file_ext.lower()
    if ext == ".pdf":
        return process_pdf(filename, content)
    if ext in {".png", ".jpg", ".jpeg"}:
        return process_image(filename, mime_type, content)
    if ext == ".xlsx":
        return process_excel(filename, content)
    if ext == ".csv":
        return process_csv(filename, content)
    if ext in {".mp3", ".wav"}:
        return process_audio(filename, mime_type, content)
    if ext == ".txt":
        return process_text(filename, content)

    return ProcessedDocument(
        filename=filename,
        file_ext=ext,
        mime_type=mime_type,
        extracted_text="",
        error=f"No processor registered for extension '{ext}'.",
    )
