"""Unit tests for normalization, settings validation, and Phase 1 DB schema invariants."""

import pytest
from pydantic import ValidationError

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.models.connection import ALL_CONNECTION_STATUSES
from app.schemas.profile import NetworkingSettingsUpdateRequest
from app.services.normalization_service import normalize_college_name, normalize_student_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("R.V. College of Engineering", "r v college of engineering"),
        ("  RVCE   Bengaluru  ", "rvce bengaluru"),
        ("BMS College of Engineering & Technology", "bms college of engineering and technology"),
        ("", ""),
        (None, ""),
    ],
)
def test_college_normalization(raw, expected):
    assert normalize_college_name(raw) == expected


def test_student_name_normalization():
    assert normalize_student_name("  Rahul   Kumar. ") == "rahul kumar"


def test_minimum_count_rule_requires_explicit_threshold():
    with pytest.raises(ValidationError):
        NetworkingSettingsUpdateRequest(mutual_rule_type="MINIMUM_COUNT", min_mutual_connections=None)
    with pytest.raises(ValidationError):
        NetworkingSettingsUpdateRequest(mutual_rule_type="MINIMUM_COUNT", min_mutual_connections=0)

    valid = NetworkingSettingsUpdateRequest(mutual_rule_type="MINIMUM_COUNT", min_mutual_connections=2)
    assert valid.min_mutual_connections == 2


def test_all_phase1_tables_registered_in_metadata():
    expected = {
        "colleges",
        "college_aliases",
        "profiles",
        "user_networking_settings",
        "uploaded_documents",
        "processing_jobs",
        "students",
        "linkedin_profiles",
        "student_profile_matches",
        "mutual_connection_checks",
        "connection_requests",
        "connection_status_history",
        "excel_reports",
        "audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_students_table_has_no_unique_constraint_on_name():
    students_table = Base.metadata.tables["students"]
    for constraint in students_table.constraints:
        if constraint.__class__.__name__ == "UniqueConstraint":
            col_names = {c.name for c in constraint.columns}
            assert "normalized_name" not in col_names
            assert "original_name" not in col_names


def test_connection_requests_covers_all_12_statuses():
    assert len(ALL_CONNECTION_STATUSES) == 12
    conn_table = Base.metadata.tables["connection_requests"]
    status_checks = [
        str(c.sqltext) for c in conn_table.constraints if c.__class__.__name__ == "CheckConstraint"
    ]
    joined = " ".join(status_checks)
    for st in ALL_CONNECTION_STATUSES:
        assert st in joined
