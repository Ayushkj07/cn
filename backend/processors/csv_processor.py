import io
from typing import Any, Dict, List

import pandas as pd

from backend.processors.excel_processor import _detect_column_roles
from backend.processors.pdf_processor import ProcessedDocument


def process_csv(filename: str, content: bytes) -> ProcessedDocument:
    """Read CSV rows/columns, detect candidate owner/date/task columns, and flag duplicate records."""
    text_sample = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text_sample = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if text_sample is None:
        return ProcessedDocument(
            filename=filename,
            file_ext=".csv",
            mime_type="text/csv",
            extracted_text="",
            error=f"CSV '{filename}' could not be decoded using UTF-8 or Latin-1.",
        )

    try:
        df = pd.read_csv(io.StringIO(text_sample))
    except Exception as exc:
        return ProcessedDocument(
            filename=filename,
            file_ext=".csv",
            mime_type="text/csv",
            extracted_text="",
            error=f"Failed to parse CSV '{filename}': {exc}",
        )

    df = df.dropna(how="all")
    columns = [str(c) for c in df.columns.tolist()]
    roles = _detect_column_roles(columns)

    duplicate_records: List[Dict[str, Any]] = []
    dup_mask = df.duplicated(keep="first")
    if dup_mask.any():
        for idx in df[dup_mask].index.tolist():
            duplicate_records.append(
                {
                    "row_number": int(idx) + 2,
                    "row_data": {str(k): ("" if pd.isna(v) else str(v)) for k, v in df.loc[idx].items()},
                }
            )

    row_lines: List[str] = []
    for idx, row in df.iterrows():
        csv_row_num = int(idx) + 2
        pairs = []
        for col in columns:
            val = row[col]
            val_str = "Not specified" if pd.isna(val) or str(val).strip() == "" else str(val).strip()
            pairs.append(f"{col}: {val_str}")
        row_lines.append(f"[Row {csv_row_num}] " + " | ".join(pairs))

    extracted_text = (
        f"[CSV: {filename} | Columns: {', '.join(columns)} | Rows: {len(df)}]\n"
        + ("\n".join(row_lines) if row_lines else "(Empty CSV)")
    )

    return ProcessedDocument(
        filename=filename,
        file_ext=".csv",
        mime_type="text/csv",
        extracted_text=extracted_text,
        metadata={
            "row_count": len(df),
            "columns": columns,
            "column_roles": roles,
            "duplicate_rows": duplicate_records,
        },
    )
