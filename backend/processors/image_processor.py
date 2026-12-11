import base64
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from backend.processors.pdf_processor import ProcessedDocument


def _try_tesseract_ocr(png_bytes: bytes) -> str | None:
    tesseract_bin = shutil.which("tesseract")
    if not tesseract_bin:
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
            tmp.write(png_bytes)
            tmp.flush()
            proc = subprocess.run(
                [tesseract_bin, tmp.name, "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
    except Exception:
        return None
    return None


def process_image(filename: str, mime_type: str, content: bytes) -> ProcessedDocument:
    """Validate image, normalize orientation, optionally run Tesseract OCR, and prepare multimodal payload."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".png"
    try:
        img = Image.open(io.BytesIO(content))
        img.verify()
        # Re-open after verify()
        img = Image.open(io.BytesIO(content))
        img = ImageOps.exif_transpose(img)
        width, height = img.size
        img_format = img.format or ext.lstrip(".").upper()

        # Convert to PNG/JPEG bytes for clean multimodal submission
        out_buf = io.BytesIO()
        target_mime = mime_type
        if img_format == "JPEG" or ext in {".jpg", ".jpeg"}:
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.save(out_buf, format="JPEG", quality=92)
            target_mime = "image/jpeg"
        else:
            img.save(out_buf, format="PNG")
            target_mime = "image/png"
        normalized_bytes = out_buf.getvalue()
    except Exception as exc:
        return ProcessedDocument(
            filename=filename,
            file_ext=ext,
            mime_type=mime_type,
            extracted_text="",
            error=f"Failed to decode image '{filename}': {exc}",
        )

    ocr_text = _try_tesseract_ocr(normalized_bytes)
    extracted_text = (
        f"[Image: {filename} ({width}x{height} {img_format})]\n"
        + (f"[Local OCR Text]\n{ocr_text}" if ocr_text else "[Attached as visual image for Multimodal AI Vision / Handwriting / Screenshot understanding]")
    )

    return ProcessedDocument(
        filename=filename,
        file_ext=ext,
        mime_type=target_mime,
        extracted_text=extracted_text,
        metadata={
            "width": width,
            "height": height,
            "format": img_format,
            "local_ocr_used": bool(ocr_text),
            "requires_multimodal_vision": True,
        },
        multimodal_parts=[
            {
                "kind": "image",
                "mime_type": target_mime,
                "data_base64": base64.b64encode(normalized_bytes).decode("ascii"),
                "label": f"{Path(filename).name} ({width}x{height})",
            }
        ],
    )
