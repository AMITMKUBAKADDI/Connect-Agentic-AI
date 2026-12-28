"""Comprehensive offline tests for Phase 1B extraction, college-first matching, providers, and Excel reporting."""

from __future__ import annotations

import io
from uuid import uuid4

import fitz
import openpyxl
import pytest

from app.core.exceptions import AppError
from app.providers.linkedin import HumanInTheLoopProvider
from app.services.extraction_service import extract_students_from_bytes, validate_uploaded_file
from app.services.matching_service import (
    decide_match_outcome,
    evaluate_college_match,
    evaluate_mutual_connection_rule,
    evaluate_secondary_signals,
)
from app.services.report_service import REPORT_AUDIT_COLUMNS, build_excel_report_bytes, sanitize_excel_cell
from app.services.url_utils import canonicalize_linkedin_url


def _make_xlsx_bytes(headers: list[str], rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_file_validation_blocks_spoofed_and_oversized_files():
    with pytest.raises(AppError) as exc:
        validate_uploaded_file("malware.exe", b"MZ\x90\x00", max_size_bytes=1024 * 1024)
    assert exc.value.code == "INVALID_FILE_TYPE"

    with pytest.raises(AppError) as exc2:
        validate_uploaded_file("fake.xlsx", b"not-a-zip-archive", max_size_bytes=1024 * 1024)
    assert exc2.value.code == "INVALID_FILE_SIGNATURE"

    with pytest.raises(AppError) as exc3:
        validate_uploaded_file("empty.pdf", b"", max_size_bytes=1024 * 1024)
    assert exc3.value.code == "EMPTY_FILE"

    with pytest.raises(AppError) as exc4:
        validate_uploaded_file("huge.pdf", b"%PDF-" + b"x" * 200, max_size_bytes=100)
    assert exc4.value.code == "FILE_TOO_LARGE"


def test_xlsx_extraction_preserves_duplicates_and_failed_rows():
    data = _make_xlsx_bytes(
        ["Student Name", "College", "Branch", "Grad Year", "Company", "Custom CTC"],
        [
            ["Rahul Kumar", "RVCE", "CSE", 2025, "Google", "30 LPA"],
            ["Rahul Kumar", "RV College of Engineering", "ECE", 2025, "Microsoft", "28 LPA"],
            ["Missing College Person", "", "ISE", 2024, "Atlassian", "25 LPA"],
            ["", "RVCE", "ME", 2025, "Bosch", "10 LPA"],
        ],
    )
    validated = validate_uploaded_file("placements.xlsx", data, max_size_bytes=10 * 1024 * 1024)
    assert validated.extension == "xlsx"

    res = extract_students_from_bytes("xlsx", data)
    # Zero silent drops: all 4 rows preserved!
    assert res.total_rows_detected == 4
    assert res.duplicate_rows_count == 2
    assert res.invalid_rows_count == 2
    assert "Custom CTC" in res.original_headers

    assert res.records[0].is_duplicate_flagged is True
    assert res.records[1].is_duplicate_flagged is True
    assert res.records[0].raw_row_data["Custom CTC"] == "30 LPA"
    assert res.records[2].validation_status == "INCOMPLETE"
    assert "Missing college name" in res.records[2].validation_errors[0]
    assert res.records[3].validation_status == "INVALID"
    assert "Missing required student name" in res.records[3].validation_errors[0]


def test_pdf_extraction_via_pymupdf_structured_lines():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 72),
        "Student Name | College | Branch | Grad Year | Company\n"
        "Asha Nair | RVCE | CSE | 2024 | Adobe\n"
        "Vikram Rao | RV College of Engineering | ECE | 2025 | Qualcomm\n",
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    res = extract_students_from_bytes("pdf", pdf_bytes)
    assert res.total_rows_detected == 2
    assert res.records[0].original_name == "Asha Nair"
    assert res.records[0].company_name == "Adobe"
    assert res.records[1].graduation_year == 2025


def test_college_first_matching_alias_mismatch_and_unverified():
    rvce_id = uuid4()
    pesu_id = uuid4()
    canonical_map = {
        "rv college of engineering": (rvce_id, "RV College of Engineering"),
        "pes university": (pesu_id, "PES University"),
    }
    alias_map = {
        "rvce": (rvce_id, "RV College of Engineering"),
        "r v college of engineering": (rvce_id, "RV College of Engineering"),
    }

    # Alias match passes Priority 1
    alias_eval = evaluate_college_match(
        student_college_raw="RVCE",
        candidate_college_raw="R.V. College of Engineering",
        canonical_map=canonical_map,
        alias_map=alias_map,
    )
    assert alias_eval.status == "MATCHED"
    assert alias_eval.method == "ALIAS_EXACT"

    # Same name/branch/year/company, DIFFERENT college -> MUST REJECT!
    mismatch_eval = evaluate_college_match(
        student_college_raw="RV College of Engineering",
        candidate_college_raw="PES University",
        canonical_map=canonical_map,
        alias_map=alias_map,
    )
    signals = evaluate_secondary_signals(
        student_name="Rahul Kumar",
        candidate_name="Rahul Kumar",
        student_branch="CSE",
        candidate_branch="CSE",
        student_grad_year=2025,
        candidate_grad_year=2025,
        student_company="Google",
        candidate_company="Google",
    )
    assert signals["name_match"] is True
    assert signals["company_match"] is True
    decision, _ = decide_match_outcome(college_eval=mismatch_eval, mutual_eval=None)
    assert mismatch_eval.status == "COLLEGE_MISMATCH"
    assert decision == "COLLEGE_MISMATCH"

    # Missing college -> COLLEGE_UNVERIFIED (never auto-match!)
    unver_eval = evaluate_college_match(
        student_college_raw="RVCE",
        candidate_college_raw=None,
        canonical_map=canonical_map,
        alias_map=alias_map,
    )
    decision_u, _ = decide_match_outcome(college_eval=unver_eval)
    assert unver_eval.status == "COLLEGE_UNVERIFIED"
    assert decision_u == "COLLEGE_UNVERIFIED"


def test_mutual_connection_rules_never_invent_threshold_or_fake_pass():
    # UNCONFIGURED rule stays unverified
    r1 = evaluate_mutual_connection_rule(
        rule_type="UNCONFIGURED", min_mutual_connections=None, mutual_count=5, data_source="user_declared"
    )
    assert r1.check_status == "MUTUAL_CONNECTION_UNVERIFIED"

    # Unavailable source never passes
    r2 = evaluate_mutual_connection_rule(
        rule_type="MINIMUM_COUNT", min_mutual_connections=2, mutual_count=None, data_source="unavailable"
    )
    assert r2.check_status == "MUTUAL_CONNECTION_UNVERIFIED"

    # Below threshold fails
    r3 = evaluate_mutual_connection_rule(
        rule_type="MINIMUM_COUNT", min_mutual_connections=3, mutual_count=2, data_source="user_declared"
    )
    assert r3.check_status == "MUTUAL_CONNECTION_FAILED"

    # Meets threshold passes
    r4 = evaluate_mutual_connection_rule(
        rule_type="MINIMUM_COUNT", min_mutual_connections=3, mutual_count=4, data_source="user_declared"
    )
    assert r4.check_status == "PASSED"


def test_human_in_the_loop_provider_never_fakes_status():
    p = HumanInTheLoopProvider()
    assert p.check_existing_connection().status == "STATUS_UNVERIFIED"
    assert p.check_existing_connection(user_declared_status="CONNECTED").status == "CONNECTED"
    assert p.check_mutual_connections().status == "UNAVAILABLE"
    assert p.prepare_or_send_request(profile_url="https://linkedin.com/in/x", external_profile_id=None, message_draft="Hi").outcome == "REQUEST_PENDING"


def test_canonical_linkedin_url_dedup():
    assert canonicalize_linkedin_url("https://www.linkedin.com/in/Rahul-Kumar/?trk=abc") == "https://linkedin.com/in/rahul-kumar"


def test_excel_report_preserves_original_columns_and_sanitizes_formulas():
    assert sanitize_excel_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_excel_cell("+1+1").startswith("'")

    xlsx_bytes, counts = build_excel_report_bytes(
        document_filename="batch.xlsx",
        original_headers=["Student Name", "College", "Custom Note"],
        rows=[
            {
                "source_row_number": 1,
                "raw_row_data": {"Student Name": "A", "College": "RVCE", "Custom Note": "=SUM(1,2)"},
                "original_student_name": "A",
                "normalized_student_name": "a",
                "placement_college_name": "RV College of Engineering",
                "candidate_profile_name": "A",
                "candidate_profile_url": "https://linkedin.com/in/a",
                "candidate_college_name": "PES University",
                "college_matching_result": "COLLEGE_MISMATCH",
                "college_match_method": "NONE",
                "mutual_connection_result": "NOT_CHECKED",
                "mutual_count": "",
                "matching_evidence": {},
                "final_matching_decision": "COLLEGE_MISMATCH",
                "connection_status": "COLLEGE_MISMATCH",
                "skip_or_failure_reason": "College differs",
                "processing_timestamp": "2026-12-27T10:00:00+00:00",
            }
        ],
        rule_snapshot={"college_first": True},
        report_version=1,
    )
    assert counts["COLLEGE_MISMATCH"] == 1
    assert counts["REQUEST_SENT"] == 0

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["Summary", "Connection Report", "Skipped & Review Queue", "Audit Metadata"]
    rep = wb["Connection Report"]
    headers = [cell.value for cell in rep[1]]
    assert headers[:3] == ["Student Name", "College", "Custom Note"]
    assert headers[3:] == REPORT_AUDIT_COLUMNS
    # Formula injection neutralized!
    assert rep.cell(row=2, column=3).value == "'=SUM(1,2)"
