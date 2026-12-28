"""Adapter stub for officially authorized LinkedIn API access (when/if approved)."""

from __future__ import annotations

from app.providers.linkedin.base import (
    ConnectionAttemptResult,
    ExistingConnectionResult,
    LinkedInProvider,
    MutualConnectionResult,
)


class AuthorizedLinkedInAPIProvider(LinkedInProvider):
    """Explicit placeholder for official OAuth APIs — refuses to fake API calls."""

    provider_name = "authorized_api"

    def check_existing_connection(
        self,
        *,
        user_declared_status: str | None = None,
        external_profile_id: str | None = None,
        profile_url: str | None = None,
    ) -> ExistingConnectionResult:
        return ExistingConnectionResult(
            status="STATUS_UNVERIFIED",
            evidence={"source": "unavailable", "note": "Official LinkedIn API credentials/scopes not configured."},
        )

    def check_mutual_connections(
        self,
        *,
        user_declared_count: int | None = None,
        data_source: str | None = None,
        external_profile_id: str | None = None,
        evidence_note: str | None = None,
    ) -> MutualConnectionResult:
        return MutualConnectionResult(
            status="UNAVAILABLE",
            mutual_count=None,
            data_source="unavailable",
            evidence={"source": "unavailable", "note": "Official LinkedIn API mutual-connection scope not available."},
        )

    def prepare_or_send_request(
        self,
        *,
        profile_url: str | None,
        external_profile_id: str | None,
        message_draft: str | None,
    ) -> ConnectionAttemptResult:
        return ConnectionAttemptResult(
            outcome="REQUEST_FAILED",
            reason="Official LinkedIn API integration is not enabled/approved yet.",
            evidence={"mode": "authorized_api", "configured": False},
        )
