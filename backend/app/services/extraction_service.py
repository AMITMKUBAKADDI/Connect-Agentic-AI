"""Deterministic PDF & Excel upload validation, extraction, normalization, and duplicate flagging."""

from __future__ import annotations

import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import fitz  # PyMuPDF
import openpyxl
import pdfplumber
import xlrd

from app.core.exceptions import AppError
from app.services.normalization_service import normalize_college_name, normalize_student_name

ALLOWED_EXTENSIONS = {"pdf", "xlsx", "xls"}
EXPECTED_MIME_MAP = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
}
_YEAR_RE = re.compile(r"\b(19[6-9]\d|20[0-4]\d)\b")
_URL_RE = re.compile(r"https?://[^\s,;]+", re.IGNORECASE)

# Flexible header aliases (case-insensitive, normalized) -> canonical student field
_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("student name", "full name", "name", "candidate name", "alumni name", "senior name"),
    "college": ("college", "college name", "institution", "institute", "university", "school"),
    "branch": ("branch", "department", "dept", "stream", "major", "specialization"),
    "graduation_year": ("graduation year", "grad year", "passing year", "year of passing", "batch", "class of", "year"),
    "company": ("company", "company name", "placed company", "employer", "organization", "current company"),
    "job_title": ("role", "job title", "designation", "position", "title"),
    "email": ("email", "email id", "email address", "mail"),
    "linkedin_url": ("linkedin", "linkedin url", "linkedin profile", "profile url"),
}


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256_checksum: str


@dataclass
class ExtractedStudentRecord:
    source_row_number: int
    original_name: str
    normalized_name: str
    original_college_name: str | None
    normalized_college_name: str | None
    branch: str | None
    graduation_year: int | None
    company_name: str | None
    job_title: str | None
    source_email: str | None
    source_linkedin_url: str | None
    raw_row_data: dict[str, Any]
    extraction_method: str
    validation_status: str
    validation_errors: list[str] = field(default_factory=list)
    possible_duplicate_group_key: str | None = None
    is_duplicate_flagged: bool = False


@dataclass
class ExtractionResult:
    original_headers: list[str]
    records: list[ExtractedStudentRecord]
    extraction_warnings: list[str] = field(default_factory=list)
    total_rows_detected: int = 0
    valid_rows_count: int = 0
    invalid_rows_count: int = 0
    duplicate_rows_count: int = 0


def validate_uploaded_file(filename: str, data: bytes, *, max_size_bytes: int) -> ValidatedUpload:
    """Validate extension, size, and file magic bytes before persisting."""
    if not filename or "." not in filename:
        raise AppError("File must have a valid extension (.pdf, .xlsx, or .xls).", code="INVALID_FILE_TYPE")

    ext = filename.rsplit(".", 1)[-1].lower().strip()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            f"Unsupported file extension '.{ext}'. Allowed types: .pdf, .xlsx, .xls.",
            code="INVALID_FILE_TYPE",
        )

    size = len(data)
    if size == 0:
        raise AppError("Uploaded file is empty.", code="EMPTY_FILE")
    if size > max_size_bytes:
        raise AppError(
            f"File exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    # Verify magic bytes to block disguised executables/scripts
    if ext == "pdf" and not data.startswith(b"%PDF-"):
        raise AppError("File content does not match a valid PDF document.", code="INVALID_FILE_SIGNATURE")
    if ext == "xlsx" and not data.startswith(b"PK\x03\x04"):
        raise AppError("File content does not match a valid .xlsx workbook.", code="INVALID_FILE_SIGNATURE")
    if ext == "xls" and not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise AppError("File content does not match a valid legacy .xls workbook.", code="INVALID_FILE_SIGNATURE")

    return ValidatedUpload(
        filename=filename,
        extension=ext,
        mime_type=EXPECTED_MIME_MAP[ext],
        size_bytes=size,
        sha256_checksum=hashlib.sha256(data).hexdigest(),
    )


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _norm_header(raw: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", raw.lower()).strip()


def _map_headers(headers: list[str]) -> dict[str, str]:
    """Map canonical student keys -> actual uploaded column header."""
    mapping: dict[str, str] = {}
    for h in headers:
        nh = re.sub(r"\s+", " ", _norm_header(h))
        if not nh:
            continue
        for canonical, aliases in _HEADER_ALIASES.items():
            if canonical in mapping:
                continue
            if nh in aliases or any(nh.startswith(a + " ") or nh.endswith(" " + a) for a in aliases):
                mapping[canonical] = h
                break
    return mapping


def _parse_year(raw: str) -> tuple[int | None, str | None]:
    if not raw:
        return None, None
    match = _YEAR_RE.search(raw)
    if not match:
        return None, f"Could not parse valid graduation year from '{raw}'."
    yr = int(match.group(1))
    if not (1960 <= yr <= 2040):
        return None, f"Graduation year {yr} is outside valid range (1960–2040)."
    return yr, None


def _build_record(
    *,
    row_number: int,
    raw_row: dict[str, Any],
    header_map: dict[str, str],
    method: str,
) -> ExtractedStudentRecord | None:
    # Skip completely blank rows
    if not any(_cell_to_str(v) for v in raw_row.values()):
        return None

    def get_field(key: str) -> str:
        col = header_map.get(key)
        return _cell_to_str(raw_row.get(col)) if col else ""

    orig_name = get_field("name")
    orig_college = get_field("college") or None
    branch = get_field("branch") or None
    year_raw = get_field("graduation_year")
    company = get_field("company") or None
    job_title = get_field("job_title") or None
    email = get_field("email") or None
    linkedin_url = get_field("linkedin_url") or None

    errors: list[str] = []
    if not orig_name:
        errors.append("Missing required student name.")
        # Keep placeholder so failed row is NEVER silently discarded!
        display_name = f"[MISSING NAME - Row {row_number}]"
    else:
        display_name = orig_name

    if not orig_college:
        errors.append("Missing college name (required for Priority-1 college matching).")

    grad_year, year_err = _parse_year(year_raw)
    if year_err:
        errors.append(year_err)

    if linkedin_url and not _URL_RE.match(linkedin_url):
        if "linkedin.com" in linkedin_url.lower():
            linkedin_url = "https://" + linkedin_url.lstrip("/")
        else:
            errors.append(f"Invalid LinkedIn URL format: '{linkedin_url}'.")

    norm_name = normalize_student_name(orig_name) if orig_name else ""
    norm_college = normalize_college_name(orig_college) if orig_college else None

    if not orig_name:
        v_status = "INVALID"
    elif not orig_college or year_err:
        v_status = "INCOMPLETE"
    else:
        v_status = "VALID"

    return ExtractedStudentRecord(
        source_row_number=row_number,
        original_name=display_name,
        normalized_name=norm_name,
        original_college_name=orig_college,
        normalized_college_name=norm_college,
        branch=branch,
        graduation_year=grad_year,
        company_name=company,
        job_title=job_title,
        source_email=email,
        source_linkedin_url=linkedin_url,
        raw_row_data={k: _cell_to_str(v) for k, v in raw_row.items()},
        extraction_method=method,
        validation_status=v_status,
        validation_errors=errors,
    )


def _flag_duplicates(records: list[ExtractedStudentRecord]) -> int:
    """Flag rows sharing the same normalized name WITHOUT overwriting or dropping any row."""
    counts = Counter(r.normalized_name for r in records if r.normalized_name)
    flagged = 0
    for rec in records:
        if rec.normalized_name and counts[rec.normalized_name] > 1:
            rec.is_duplicate_flagged = True
            college_part = rec.normalized_college_name or "unknown-college"
            rec.possible_duplicate_group_key = f"{rec.normalized_name}|{college_part}"
            if rec.validation_status == "VALID":
                rec.validation_status = "DUPLICATE_FLAGGED"
            flagged += 1
    return flagged


def _finalize(headers: list[str], records: list[ExtractedStudentRecord], warnings: list[str]) -> ExtractionResult:
    dup_count = _flag_duplicates(records)
    valid_count = sum(1 for r in records if r.validation_status in ("VALID", "DUPLICATE_FLAGGED"))
    invalid_count = sum(1 for r in records if r.validation_status in ("INCOMPLETE", "INVALID"))
    return ExtractionResult(
        original_headers=headers,
        records=records,
        extraction_warnings=warnings,
        total_rows_detected=len(records),
        valid_rows_count=valid_count,
        invalid_rows_count=invalid_count,
        duplicate_rows_count=dup_count,
    )


def _extract_xlsx(data: bytes) -> ExtractionResult:
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return _finalize([], [], ["Workbook contains no rows."])

    headers = [_cell_to_str(h) or f"Column_{i + 1}" for i, h in enumerate(rows[0])]
    header_map = _map_headers(headers)
    warnings: list[str] = []
    if "name" not in header_map:
        warnings.append("Could not auto-detect a Student Name column; please verify headers.")
    if "college" not in header_map:
        warnings.append("Could not auto-detect a College column; college matching requires manual input.")

    records: list[ExtractedStudentRecord] = []
    for idx, values in enumerate(rows[1:], start=1):
        raw_row = {headers[i]: (values[i] if i < len(values) else "") for i in range(len(headers))}
        rec = _build_record(row_number=idx, raw_row=raw_row, header_map=header_map, method="openpyxl")
        if rec is not None:
            records.append(rec)
    return _finalize(headers, records, warnings)


def _extract_xls(data: bytes) -> ExtractionResult:
    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    if sheet.nrows == 0:
        return _finalize([], [], ["Spreadsheet contains no rows."])

    headers = [_cell_to_str(sheet.cell_value(0, c)) or f"Column_{c + 1}" for c in range(sheet.ncols)]
    header_map = _map_headers(headers)
    warnings: list[str] = []
    if "name" not in header_map:
        warnings.append("Could not auto-detect a Student Name column; please verify headers.")
    if "college" not in header_map:
        warnings.append("Could not auto-detect a College column; college matching requires manual input.")

    records: list[ExtractedStudentRecord] = []
    for r in range(1, sheet.nrows):
        raw_row = {headers[c]: sheet.cell_value(r, c) for c in range(sheet.ncols)}
        rec = _build_record(row_number=r, raw_row=raw_row, header_map=header_map, method="xlrd")
        if rec is not None:
            records.append(rec)
    return _finalize(headers, records, warnings)


def _extract_pdf(data: bytes) -> ExtractionResult:
    """Try pdfplumber table extraction first; fall back to PyMuPDF text lines if no tables found."""
    warnings: list[str] = []
    records: list[ExtractedStudentRecord] = []
    headers: list[str] = []

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        row_counter = 0
        header_map: dict[str, str] = {}
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for table in tables:
                clean_rows = [[_cell_to_str(c) for c in row] for row in table if row and any(_cell_to_str(c) for c in row)]
                if not clean_rows:
                    continue
                if not headers:
                    headers = [c or f"Column_{i + 1}" for i, c in enumerate(clean_rows[0])]
                    header_map = _map_headers(headers)
                    data_rows = clean_rows[1:]
                else:
                    # Skip repeated header rows on subsequent pages
                    first = [_cell_to_str(c) for c in clean_rows[0]]
                    data_rows = clean_rows[1:] if first == headers else clean_rows

                for values in data_rows:
                    row_counter += 1
                    raw_row = {headers[i]: (values[i] if i < len(values) else "") for i in range(len(headers))}
                    rec = _build_record(row_number=row_counter, raw_row=raw_row, header_map=header_map, method="pdfplumber")
                    if rec is not None:
                        records.append(rec)

    if records:
        return _finalize(headers, records, warnings)

    # Fallback: PyMuPDF deterministic line-based text extraction (comma/pipe/tab delimited)
    doc = fitz.open(stream=data, filetype="pdf")
    lines: list[str] = []
    for page in doc:
        for ln in page.get_text("text").splitlines():
            stripped = ln.strip()
            if stripped:
                lines.append(stripped)
    doc.close()

    if not lines:
        return _finalize([], [], ["No extractable text found in PDF (file may be scanned image; manual entry or opt-in Gemini extraction required)."])

    # Detect delimiter if structured text lines exist
    delim = None
    for candidate_delim in ("|", "\t", ","):
        if candidate_delim in lines[0]:
            delim = candidate_delim
            break

    if delim:
        headers = [p.strip() or f"Column_{i + 1}" for i, p in enumerate(lines[0].split(delim))]
        header_map = _map_headers(headers)
        for idx, line in enumerate(lines[1:], start=1):
            parts = [p.strip() for p in line.split(delim)]
            raw_row = {headers[i]: (parts[i] if i < len(parts) else "") for i in range(len(headers))}
            rec = _build_record(row_number=idx, raw_row=raw_row, header_map=header_map, method="pymupdf")
            if rec is not None:
                records.append(rec)
    else:
        headers = ["Raw Line"]
        warnings.append("PDF appears unstructured; lines captured for manual review without invoking Gemini.")
        for idx, line in enumerate(lines, start=1):
            rec = ExtractedStudentRecord(
                source_row_number=idx,
                original_name=line[:180],
                normalized_name=normalize_student_name(line[:180]),
                original_college_name=None,
                normalized_college_name=None,
                branch=None,
                graduation_year=None,
                company_name=None,
                job_title=None,
                source_email=None,
                source_linkedin_url=None,
                raw_row_data={"Raw Line": line},
                extraction_method="pymupdf",
                validation_status="INCOMPLETE",
                validation_errors=["Unstructured PDF line — review and split fields manually before matching."],
            )
            records.append(rec)

    return _finalize(headers, records, warnings)


def extract_students_from_bytes(extension: str, data: bytes) -> ExtractionResult:
    """Route validated document bytes to the appropriate deterministic extractor."""
    ext = extension.lower()
    if ext == "xlsx":
        return _extract_xlsx(data)
    if ext == "xls":
        return _extract_xls(data)
    if ext == "pdf":
        return _extract_pdf(data)
    raise AppError(f"Unsupported extension for extraction: {extension}", code="INVALID_FILE_TYPE")
