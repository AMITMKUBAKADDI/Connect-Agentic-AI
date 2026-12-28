"""Default safe MVP provider: human-in-the-loop, zero unauthorized automation."""

from __future__ import annotations

from app.providers.linkedin.base import (
    ConnectionAttemptResult,
    ExistingConnectionResult,
    LinkedInProvider,
    MutualConnectionResult,
)


class HumanInTheLoopProvider(LinkedInProvider):
    """Never scrapes or fakes statuses. Unverified fields explicitly remain UNVERIFIED."""

    provider_name = "human_in_the_loop"

    def check_existing_connection(
        self,
        *,
        user_declared_status: str | None = None,
        external_profile_id: str | None = None,
        profile_url: str | None = None,
    ) -> ExistingConnectionResult:
        if user_declared_status == "CONNECTED":
            return ExistingConnectionResult(
                status="CONNECTED",
                evidence={"source": "user_declared", "note": "User confirmed already connected."},
            )
        if user_declared_status == "NOT_CONNECTED":
            return ExistingConnectionResult(
                status="NOT_CONNECTED",
                evidence={"source": "user_declared", "note": "User confirmed not yet connected."},
            )
        return ExistingConnectionResult(
            status="STATUS_UNVERIFIED",
            evidence={
                "source": "unavailable",
                "note": "No authorized LinkedIn API connection status available; requires user verification.",
            },
        )

    def check_mutual_connections(
        self,
        *,
        user_declared_count: int | None = None,
        data_source: str | None = None,
        external_profile_id: str | None = None,
        evidence_note: str | None = None,
    ) -> MutualConnectionResult:
        if user_declared_count is not None and user_declared_count >= 0:
            src = data_source if data_source in ("user_declared", "manual_verified") else "user_declared"
            return MutualConnectionResult(
                status="VERIFIED_COUNT",
                mutual_count=user_declared_count,
                data_source=src,
                evidence={"source": src, "note": evidence_note or "Count supplied by authenticated user."},
            )
        return MutualConnectionResult(
            status="UNAVAILABLE",
            mutual_count=None,
            data_source="unavailable",
            evidence={
                "source": "unavailable",
                "note": "Mutual connection count unavailable without authorized API or user input.",
            },
        )

    def prepare_or_send_request(
        self,
        *,
        profile_url: str | None,
        external_profile_id: str | None,
        message_draft: str | None,
    ) -> ConnectionAttemptResult:
        return ConnectionAttemptResult(
            outcome="REQUEST_PENDING",
            provider_reference_id=None,
            reason="Awaiting user to send manually on LinkedIn and confirm in app.",
            evidence={
                "mode": "human_in_the_loop",
                "profile_url": profile_url,
                "has_message_draft": bool(message_draft),
            },
        )
