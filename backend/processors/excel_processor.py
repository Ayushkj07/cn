import io
from typing import Any, Dict, List

import pandas as pd

from backend.processors.pdf_processor import ProcessedDocument


def _detect_column_roles(columns: List[str]) -> Dict[str, List[str]]:
    lower_cols = [(str(c), str(c).lower()) for c in columns]
    return {
        "name_columns": [orig for orig, low in lower_cols if any(k in low for k in ("owner", "assignee", "name", "person", "lead", "who", "contact", "email"))],
        "date_columns": [orig for orig, low in lower_cols if any(k in low for k in ("date", "deadline", "due", "time", "schedule", "target"))],
        "task_columns": [orig for orig, low in lower_cols if any(k in low for k in ("task", "action", "item", "title", "deliverable", "milestone", "summary", "description"))],
    }


def process_excel(filename: str, content: bytes) -> ProcessedDocument:
    """Read Excel (.xlsx) sheets, rows, columns, candidate entities, and detect duplicate rows."""
    try:
        excel_file = pd.ExcelFile(io.BytesIO(content), engine="openpyxl")
    except Exception as exc:
        return ProcessedDocument(
            filename=filename,
            file_ext=".xlsx",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            extracted_text="",
            error=f"Failed to parse Excel workbook '{filename}': {exc}",
        )

    sheet_sections: List[str] = []
    sheet_summaries: List[Dict[str, Any]] = []
    duplicate_records: List[Dict[str, Any]] = []
    total_rows = 0

    for sheet_name in excel_file.sheet_names:
        df = pd.read_excel(excel_file, sheet_name=sheet_name)
        df = df.dropna(how="all")
        columns = [str(c) for c in df.columns.tolist()]
        roles = _detect_column_roles(columns)
        total_rows += len(df)

        # Detect duplicate rows
        dup_mask = df.duplicated(keep="first")
        if dup_mask.any():
            for idx in df[dup_mask].index.tolist():
                duplicate_records.append(
                    {
                        "sheet": sheet_name,
                        "row_number": int(idx) + 2,  # +2 accounts for 1-based Excel header + 0-index
                        "row_data": {str(k): ("" if pd.isna(v) else str(v)) for k, v in df.loc[idx].items()},
                    }
                )

        row_lines: List[str] = []
        for idx, row in df.iterrows():
            excel_row_num = int(idx) + 2
            pairs = []
            for col in columns:
                val = row[col]
                val_str = "Not specified" if pd.isna(val) or str(val).strip() == "" else str(val).strip()
                pairs.append(f"{col}: {val_str}")
            row_lines.append(f"[Sheet '{sheet_name}' Row {excel_row_num}] " + " | ".join(pairs))

        sheet_summaries.append(
            {
                "sheet_name": sheet_name,
                "row_count": len(df),
                "columns": columns,
                "column_roles": roles,
            }
        )
        header_line = f"[Sheet: {sheet_name} | Columns: {', '.join(columns)} | Rows: {len(df)}]"
        sheet_sections.append(header_line + "\n" + ("\n".join(row_lines) if row_lines else "(No data rows)"))

    if total_rows == 0 and not sheet_summaries:
        return ProcessedDocument(
            filename=filename,
            file_ext=".xlsx",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            extracted_text="",
            error=f"Excel workbook '{filename}' contains no sheets or readable rows.",
        )

    return ProcessedDocument(
        filename=filename,
        file_ext=".xlsx",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        extracted_text="\n\n".join(sheet_sections),
        metadata={
            "sheet_count": len(excel_file.sheet_names),
            "total_rows": total_rows,
            "sheets": sheet_summaries,
            "duplicate_rows": duplicate_records,
        },
    )
