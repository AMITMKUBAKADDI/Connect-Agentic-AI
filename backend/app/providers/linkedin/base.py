"""Abstract LinkedIn provider interface — NO scraping, cookies, passwords, or click-bots."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ExistingConnectionResult:
    status: Literal["CONNECTED", "NOT_CONNECTED", "STATUS_UNVERIFIED"]
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MutualConnectionResult:
    status: Literal["VERIFIED_COUNT", "UNAVAILABLE"]
    mutual_count: int | None = None
    data_source: Literal["authorized_api", "user_declared", "manual_verified", "unavailable"] = "unavailable"
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ConnectionAttemptResult:
    outcome: Literal["REQUEST_PENDING", "REQUEST_SENT", "REQUEST_FAILED"]
    provider_reference_id: str | None = None
    reason: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


class LinkedInProvider(ABC):
    """Provider boundary so networking logic stays decoupled from any single LinkedIn mode."""

    provider_name: str

    @abstractmethod
    def check_existing_connection(
        self,
        *,
        user_declared_status: str | None = None,
        external_profile_id: str | None = None,
        profile_url: str | None = None,
    ) -> ExistingConnectionResult:
        """Check whether the user is already connected without fabricating status."""

    @abstractmethod
    def check_mutual_connections(
        self,
        *,
        user_declared_count: int | None = None,
        data_source: str | None = None,
        external_profile_id: str | None = None,
        evidence_note: str | None = None,
    ) -> MutualConnectionResult:
        """Return verifiable mutual-connection info or UNAVAILABLE."""

    @abstractmethod
    def prepare_or_send_request(
        self,
        *,
        profile_url: str | None,
        external_profile_id: str | None,
        message_draft: str | None,
    ) -> ConnectionAttemptResult:
        """Prepare human-in-the-loop workflow OR call officially authorized API."""
