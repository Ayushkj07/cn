import base64
import io
import wave
from typing import Any, Dict

from backend.processors.pdf_processor import ProcessedDocument


def process_audio(filename: str, mime_type: str, content: bytes) -> ProcessedDocument:
    """Inspect audio file metadata and prepare binary payload for multimodal speech-to-text transcription."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".wav"
    metadata: Dict[str, Any] = {
        "file_size_bytes": len(content),
        "requires_speech_to_text": True,
    }

    if ext == ".wav":
        try:
            with wave.open(io.BytesIO(content), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                channels = wf.getnchannels()
                duration_sec = round(frames / float(rate), 2) if rate else 0.0
                metadata.update(
                    {
                        "channels": channels,
                        "sample_rate_hz": rate,
                        "duration_seconds": duration_sec,
                    }
                )
        except Exception as exc:
            return ProcessedDocument(
                filename=filename,
                file_ext=ext,
                mime_type=mime_type,
                extracted_text="",
                error=f"Invalid WAV audio '{filename}': {exc}",
            )
        canonical_mime = "audio/wav"
    else:
        canonical_mime = "audio/mpeg"

    return ProcessedDocument(
        filename=filename,
        file_ext=ext,
        mime_type=canonical_mime,
        extracted_text=(
            f"[Audio Recording: {filename} | Format: {ext.lstrip('.').upper()} | "
            f"Size: {len(content)} bytes"
            + (f" | Duration: {metadata['duration_seconds']}s" if "duration_seconds" in metadata else "")
            + "]\n[Audio stream attached for speech-to-text transcription and task/deadline extraction]"
        ),
        metadata=metadata,
        multimodal_parts=[
            {
                "kind": "audio",
                "mime_type": canonical_mime,
                "data_base64": base64.b64encode(content).decode("ascii"),
                "label": filename,
            }
        ],
    )
