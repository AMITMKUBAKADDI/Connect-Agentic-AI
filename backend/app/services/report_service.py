"""Auditable 4-sheet Excel status report generator (openpyxl, formula-injection safe)."""

from __future__ import annotations

import io
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from app.db.models.connection import ALL_CONNECTION_STATUSES

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

STATUS_COLORS: dict[str, str] = {
    "REQUEST_SENT": "D1FAE5",
    "ALREADY_CONNECTED": "DBEAFE",
    "USER_NOT_FOUND": "E2E8F0",
    "COLLEGE_MISMATCH": "FFE4E6",
    "COLLEGE_UNVERIFIED": "FEF3C7",
    "MUTUAL_CONNECTION_FAILED": "FFE4E6",
    "MUTUAL_CONNECTION_UNVERIFIED": "FEF3C7",
    "SKIPPED": "F1F5F9",
    "REQUEST_PENDING": "E0E7FF",
    "REQUEST_FAILED": "FECDD3",
    "STATUS_UNVERIFIED": "FEF3C7",
    "MANUAL_REVIEW_REQUIRED": "FEF3C7",
}

REPORT_AUDIT_COLUMNS = [
    "RVCE_AI_Source_Row",
    "RVCE_AI_Original_Student_Name",
    "RVCE_AI_Normalized_Student_Name",
    "RVCE_AI_Placement_College",
    "RVCE_AI_Candidate_Profile_Name",
    "RVCE_AI_Candidate_Profile_URL",
    "RVCE_AI_Candidate_College",
    "RVCE_AI_College_Match_Result",
    "RVCE_AI_College_Match_Method",
    "RVCE_AI_Mutual_Connection_Result",
    "RVCE_AI_Mutual_Count",
    "RVCE_AI_Matching_Evidence",
    "RVCE_AI_Final_Matching_Decision",
    "RVCE_AI_Connection_Status",
    "RVCE_AI_Skip_Or_Failure_Reason",
    "RVCE_AI_Processing_Timestamp",
]


def sanitize_excel_cell(value: Any) -> Any:
    """Prevent CSV/Excel formula injection on untrusted text values."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def build_excel_report_bytes(
    *,
    document_filename: str,
    original_headers: list[str],
    rows: list[dict[str, Any]],
    rule_snapshot: dict[str, Any],
    report_version: int,
) -> tuple[bytes, dict[str, int]]:
    """Build the 4-sheet auditable .xlsx report preserving all original columns."""
    wb = openpyxl.Workbook()
    now_iso = datetime.now(tz=UTC).isoformat()

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    audit_header_fill = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")

    status_counts = Counter(r.get("connection_status") or "MANUAL_REVIEW_REQUIRED" for r in rows)
    summary_dict = {st: int(status_counts.get(st, 0)) for st in ALL_CONNECTION_STATUSES}

    # --- Sheet 1: Summary ---
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["RVCE Connect AI — Auditable Connection Status Report"])
    ws_sum["A1"].font = Font(bold=True, size=14, color="0F172A")
    ws_sum.append(["Original Document", sanitize_excel_cell(document_filename)])
    ws_sum.append(["Report Version", f"v{report_version}"])
    ws_sum.append(["Generated At (UTC)", now_iso])
    ws_sum.append(["Total Students", len(rows)])
    ws_sum.append(["Mutual Rule Snapshot", sanitize_excel_cell(str(rule_snapshot))])
    ws_sum.append([])
    ws_sum.append(["Connection Status", "Count"])
    ws_sum["A8"].fill = header_fill
    ws_sum["B8"].fill = header_fill
    ws_sum["A8"].font = header_font
    ws_sum["B8"].font = header_font
    for st in ALL_CONNECTION_STATUSES:
        r_idx = ws_sum.max_row + 1
        ws_sum.append([st, summary_dict[st]])
        fill = PatternFill(start_color=STATUS_COLORS[st], end_color=STATUS_COLORS[st], fill_type="solid")
        ws_sum.cell(row=r_idx, column=1).fill = fill
    ws_sum.column_dimensions["A"].width = 34
    ws_sum.column_dimensions["B"].width = 48

    # --- Sheet 2: Connection Report (All original columns + 16 audit columns) ---
    ws_rep = wb.create_sheet("Connection Report")
    combined_headers = list(original_headers) + REPORT_AUDIT_COLUMNS
    ws_rep.append(combined_headers)
    for col_idx in range(1, len(combined_headers) + 1):
        cell = ws_rep.cell(row=1, column=col_idx)
        cell.fill = header_fill if col_idx <= len(original_headers) else audit_header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    status_col_idx = len(original_headers) + REPORT_AUDIT_COLUMNS.index("RVCE_AI_Connection_Status") + 1
    url_col_idx = len(original_headers) + REPORT_AUDIT_COLUMNS.index("RVCE_AI_Candidate_Profile_URL") + 1

    attention_rows: list[list[Any]] = []
    for row_data in rows:
        raw_orig = row_data.get("raw_row_data") or {}
        orig_vals = [sanitize_excel_cell(raw_orig.get(h, "")) for h in original_headers]
        st = row_data.get("connection_status") or "MANUAL_REVIEW_REQUIRED"
        profile_url = row_data.get("candidate_profile_url") or ""
        audit_vals = [
            row_data.get("source_row_number", ""),
            sanitize_excel_cell(row_data.get("original_student_name", "")),
            sanitize_excel_cell(row_data.get("normalized_student_name", "")),
            sanitize_excel_cell(row_data.get("placement_college_name", "")),
            sanitize_excel_cell(row_data.get("candidate_profile_name", "")),
            sanitize_excel_cell(profile_url),
            sanitize_excel_cell(row_data.get("candidate_college_name", "")),
            sanitize_excel_cell(row_data.get("college_matching_result", "NOT_EVALUATED")),
            sanitize_excel_cell(row_data.get("college_match_method", "")),
            sanitize_excel_cell(row_data.get("mutual_connection_result", "NOT_CHECKED")),
            row_data.get("mutual_count", ""),
            sanitize_excel_cell(str(row_data.get("matching_evidence", "{}"))),
            sanitize_excel_cell(row_data.get("final_matching_decision", "USER_NOT_FOUND")),
            st,
            sanitize_excel_cell(row_data.get("skip_or_failure_reason", "")),
            sanitize_excel_cell(row_data.get("processing_timestamp", now_iso)),
        ]
        full_row = orig_vals + audit_vals
        r_idx = ws_rep.max_row + 1
        ws_rep.append(full_row)

        if st in STATUS_COLORS:
            ws_rep.cell(row=r_idx, column=status_col_idx).fill = PatternFill(
                start_color=STATUS_COLORS[st], end_color=STATUS_COLORS[st], fill_type="solid"
            )
        if profile_url and profile_url.startswith(("https://", "http://")):
            link_cell = ws_rep.cell(row=r_idx, column=url_col_idx)
            link_cell.hyperlink = profile_url
            link_cell.font = Font(color="1D4ED8", underline="single")

        if st not in ("REQUEST_SENT", "ALREADY_CONNECTED"):
            attention_rows.append([
                row_data.get("source_row_number", ""),
                sanitize_excel_cell(row_data.get("original_student_name", "")),
                sanitize_excel_cell(row_data.get("placement_college_name", "")),
                sanitize_excel_cell(row_data.get("candidate_college_name", "")),
                st,
                sanitize_excel_cell(row_data.get("skip_or_failure_reason", "")),
            ])

    ws_rep.freeze_panes = "A2"
    ws_rep.auto_filter.ref = ws_rep.dimensions
    for i, h in enumerate(combined_headers, start=1):
        col_letter = openpyxl.utils.get_column_letter(i)
        ws_rep.column_dimensions[col_letter].width = min(40, max(16, len(str(h)) + 4))

    # --- Sheet 3: Skipped & Review Queue ---
    ws_att = wb.create_sheet("Skipped & Review Queue")
    att_headers = ["Source Row", "Student Name", "Placement College", "Candidate College", "Status", "Reason"]
    ws_att.append(att_headers)
    for col_idx in range(1, len(att_headers) + 1):
        c = ws_att.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
    for ar in attention_rows:
        ws_att.append(ar)
    ws_att.freeze_panes = "A2"
    for col_letter, width in zip("ABCDEF", (12, 26, 28, 28, 28, 52), strict=True):
        ws_att.column_dimensions[col_letter].width = width

    # --- Sheet 4: Audit Metadata ---
    ws_meta = wb.create_sheet("Audit Metadata")
    ws_meta.append(["Field", "Value"])
    ws_meta["A1"].fill = header_fill
    ws_meta["B1"].fill = header_fill
    ws_meta["A1"].font = header_font
    ws_meta["B1"].font = header_font
    ws_meta.append(["Platform", "RVCE Connect AI"])
    ws_meta.append(["Document Filename", sanitize_excel_cell(document_filename)])
    ws_meta.append(["Report Version", report_version])
    ws_meta.append(["Generated At (UTC)", now_iso])
    ws_meta.append(["Formula Injection Sanitization", "Enabled (leading =,+,-,@,tab,cr neutralized)"])
    ws_meta.append(["LinkedIn Safety Mode", "No scraping or unauthorized automation; REQUEST_SENT requires verification."])
    ws_meta.column_dimensions["A"].width = 34
    ws_meta.column_dimensions["B"].width = 72

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), summary_dict
