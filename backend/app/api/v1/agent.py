"""Phase 2 Step 2.3 endpoints: Capability Manifest, 3-Tool LangGraph Chat, Approvals & Audit Logging."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpointer import get_postgres_checkpointer
from app.agent.graph import build_agent_graph
from app.agent.handlers.networking_handlers import DOMAIN_HANDLERS
from app.agent.llm import get_gemini_chat_model
from app.agent.policy import evaluate_execution_policy
from app.agent.tools import (
    build_discover_capabilities_tool,
    build_execute_capability_tool,
    build_get_capability_details_tool,
)
from app.api.deps import get_authenticated_db, get_current_profile, get_request_id
from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.agent import AgentConversation, AgentMessage, AgentPendingApproval, Capability
from app.db.models.audit import AuditLog
from app.db.models.profile import Profile
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentMessageResponse,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    CapabilityManifestItem,
    CapabilityManifestResponse,
    ConversationCreateRequest,
    ConversationResponse,
)
from app.services.notification_service import push_notification_event

capabilities_router = APIRouter(prefix="/capabilities", tags=["Capabilities (Phase 2)"])
agent_router = APIRouter(prefix="/agent", tags=["Agentic AI (Phase 2)"])


def _role_permissions(role: str) -> list[str]:
    base = ["ui:navigate", "ui:read", "networking:read"]
    if role == "admin":
        base.extend(["admin:all", "capabilities:manage"])
    return base


@capabilities_router.get("/manifest", response_model=CapabilityManifestResponse)
async def get_capabilities_manifest(
    _profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> CapabilityManifestResponse:
    rows = (
        await session.execute(
            select(Capability)
            .where(Capability.status == "active")
            .order_by(Capability.module.asc(), Capability.capability_id.asc())
        )
    ).scalars().all()
    items = [CapabilityManifestItem.model_validate(r) for r in rows]
    return CapabilityManifestResponse(count=len(items), items=items)


@agent_router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
) -> ConversationResponse:
    conv = AgentConversation(
        user_id=profile.id,
        title=payload.title.strip(),
        last_page=payload.current_page,
        last_module=payload.current_module,
    )
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return ConversationResponse.model_validate(conv)


@agent_router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    limit: int = Query(default=20, ge=1, le=100),
) -> list[ConversationResponse]:
    rows = (
        await session.execute(
            select(AgentConversation)
            .where(AgentConversation.user_id == profile.id, AgentConversation.status != "deleted")
            .order_by(AgentConversation.last_message_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [ConversationResponse.model_validate(r) for r in rows]


@agent_router.get("/conversations/{conversation_id}/messages", response_model=list[AgentMessageResponse])
async def list_conversation_messages(
    conversation_id: UUID,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AgentMessageResponse]:
    conv = (
        await session.execute(
            select(AgentConversation).where(
                AgentConversation.id == conversation_id,
                AgentConversation.user_id == profile.id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise NotFoundError("Conversation not found.", code="CONVERSATION_NOT_FOUND")

    rows = (
        await session.execute(
            select(AgentMessage)
            .where(
                AgentMessage.conversation_id == conversation_id,
                AgentMessage.user_id == profile.id,
            )
            .order_by(AgentMessage.created_at.asc())
            .limit(limit)
        )
    ).scalars().all()
    return [AgentMessageResponse.model_validate(r) for r in rows]


@agent_router.post("/chat", response_model=AgentChatResponse)
async def chat_with_agent(
    payload: AgentChatRequest,
    request: Request,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentChatResponse:
    """Run Step 2.3 LangGraph 3-tool agent (discover -> inspect -> policy-checked execute)."""
    llm = get_gemini_chat_model(settings)
    req_id = get_request_id(request)

    if payload.conversation_id is not None:
        conv = (
            await session.execute(
                select(AgentConversation).where(
                    AgentConversation.id == payload.conversation_id,
                    AgentConversation.user_id == profile.id,
                )
            )
        ).scalar_one_or_none()
        if conv is None:
            raise NotFoundError("Conversation not found.", code="CONVERSATION_NOT_FOUND")
    else:
        conv = AgentConversation(
            user_id=profile.id,
            title=payload.message.strip()[:80],
            last_page=payload.current_page,
            last_module=payload.current_module,
        )
        session.add(conv)
        await session.flush()

    history_rows = (
        await session.execute(
            select(AgentMessage)
            .where(AgentMessage.conversation_id == conv.id, AgentMessage.user_id == profile.id)
            .order_by(AgentMessage.created_at.desc())
            .limit(10)
        )
    ).scalars().all()
    lc_messages: list[BaseMessage] = []
    for row in reversed(history_rows):
        if row.role == "user":
            lc_messages.append(HumanMessage(content=row.content))
        elif row.role == "assistant":
            lc_messages.append(AIMessage(content=row.content))
    lc_messages.append(HumanMessage(content=payload.message))

    session.add(
        AgentMessage(
            conversation_id=conv.id,
            user_id=profile.id,
            role="user",
            content=payload.message,
            structured_payload={"current_page": payload.current_page, "current_module": payload.current_module},
        )
    )
    await session.flush()

    caps = list((await session.execute(select(Capability).where(Capability.status == "active"))).scalars().all())
    perms = _role_permissions(profile.role)

    async def _run_domain_handler(handler_key: str, args: dict) -> dict:
        fn = DOMAIN_HANDLERS.get(handler_key)
        if fn is None:
            return {"error": f"Unknown domain handler '{handler_key}'."}
        return await fn(session=session, user_id=profile.id, arguments=args, settings=settings)

    # Agent mode (default) binds all 3 tools; Ask mode binds ONLY 2 read-only tools (cannot execute!)
    tools = [
        build_discover_capabilities_tool(capabilities=caps, user_permissions=perms, current_page=payload.current_page),
        build_get_capability_details_tool(capabilities=caps, user_permissions=perms, current_page=payload.current_page),
    ]
    if payload.mode == "agent":
        tools.append(
            build_execute_capability_tool(
                capabilities=caps,
                user_permissions=perms,
                current_page=payload.current_page,
                domain_runner=_run_domain_handler,
            )
        )
    checkpointer = get_postgres_checkpointer(settings)
    graph = build_agent_graph(model=llm, tools=tools, checkpointer=checkpointer)
    thread_id = f"{profile.id}:{conv.id}"

    result = await graph.ainvoke(
        {
            "user_id": str(profile.id),
            "thread_id": thread_id,
            "user_role": profile.role,
            "user_permissions": perms,
            "mode": payload.mode,
            "current_page": payload.current_page,
            "current_module": payload.current_module,
            "messages": lc_messages,
            "discovered_capabilities": [],
            "selected_capability": None,
            "frontend_actions": [],
            "domain_results": [],
            "pending_approval": None,
            "audit_events": [],
            "tool_calls_trace": [],
            "final_response": "",
        },
        config={"configurable": {"thread_id": thread_id}} if checkpointer is not None else None,
    )

    reply = result["final_response"]
    discovered = result["discovered_capabilities"]
    selected = result.get("selected_capability")
    ui_actions = result.get("frontend_actions") or []
    domain_results = result.get("domain_results") or []
    pending_raw = result.get("pending_approval")
    trace = result["tool_calls_trace"]

    # Persist any sensitive-action approval pause
    pending_dto: dict | None = None
    pending_id: UUID | None = None
    if pending_raw is not None:
        approval = AgentPendingApproval(
            user_id=profile.id,
            conversation_id=conv.id,
            capability_id=pending_raw["capability_id"],
            checkpoint_id=f"{conv.id}:{req_id or 'turn'}",
            proposed_arguments=pending_raw.get("proposed_arguments") or {},
            reason=pending_raw.get("reason") or "Sensitive action requires confirmation.",
            status="pending",
            expires_at=datetime.now(tz=UTC) + timedelta(minutes=30),
        )
        session.add(approval)
        await session.flush()
        pending_id = approval.id
        pending_dto = {
            **pending_raw,
            "approval_id": str(approval.id),
            "status": approval.status,
            "expires_at": approval.expires_at.isoformat(),
        }

    # Persist immutable audit logs for every execution attempt
    for ev in result.get("audit_events") or []:
        cap_id = ev.get("capability_id")
        valid_cap_id = cap_id if any(c.capability_id == cap_id for c in caps) else None
        session.add(
            AuditLog(
                user_id=profile.id,
                actor_type="agent",
                action=str(ev.get("action", "agent.capability.execute")),
                resource_type=str(ev.get("resource_type", "capability")),
                resource_id=str(ev.get("resource_id", "")),
                capability_id=valid_cap_id,
                request_id=req_id,
                outcome=str(ev.get("outcome", "denied")),
                details=ev.get("details") or {},
            )
        )

    asst_msg = AgentMessage(
        conversation_id=conv.id,
        user_id=profile.id,
        role="assistant",
        content=reply,
        pending_approval_id=pending_id,
        structured_payload={
            "mode": payload.mode,
            "discovered_capabilities": discovered,
            "selected_capability": selected,
            "ui_actions": ui_actions if payload.mode == "agent" else [],
            "domain_results": domain_results if payload.mode == "agent" else [],
            "pending_approval": pending_dto if payload.mode == "agent" else None,
            "tool_calls": trace,
        },
    )
    session.add(asst_msg)
    conv.last_page = payload.current_page
    conv.last_module = payload.current_module
    conv.last_message_at = datetime.now(tz=UTC)
    await session.commit()
    await session.refresh(asst_msg)

    return AgentChatResponse(
        conversation_id=conv.id,
        mode=payload.mode,
        reply=reply,
        discovered_capabilities=discovered,
        selected_capability=selected,
        ui_actions=ui_actions if payload.mode == "agent" else [],
        domain_results=domain_results if payload.mode == "agent" else [],
        pending_approval=pending_dto if payload.mode == "agent" else None,
        tool_calls=trace,
        assistant_message_id=asst_msg.id,
    )


@agent_router.post("/approvals/{approval_id}/decision", response_model=ApprovalDecisionResponse)
async def decide_pending_approval(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    profile: Annotated[Profile, Depends(get_current_profile)],
    session: Annotated[AsyncSession, Depends(get_authenticated_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApprovalDecisionResponse:
    """Approve or reject a paused sensitive capability (re-checks permissions & expiration!)."""
    approval = (
        await session.execute(
            select(AgentPendingApproval).where(
                AgentPendingApproval.id == approval_id,
                AgentPendingApproval.user_id == profile.id,
            )
        )
    ).scalar_one_or_none()
    if approval is None:
        raise NotFoundError("Pending approval not found.", code="APPROVAL_NOT_FOUND")
    if approval.status != "pending":
        raise ConflictError(f"Approval already resolved with status '{approval.status}'.", code="APPROVAL_ALREADY_DECIDED")

    now = datetime.now(tz=UTC)
    if approval.expires_at < now:
        approval.status = "expired"
        approval.decided_at = now
        await session.commit()
        raise ConflictError("Approval request has expired.", code="APPROVAL_EXPIRED")

    approval.decided_at = now
    if payload.decision == "rejected":
        approval.status = "rejected"
        session.add(
            AuditLog(
                user_id=profile.id,
                actor_type="user",
                action="agent.approval.reject",
                resource_type="capability",
                resource_id=approval.capability_id,
                capability_id=approval.capability_id,
                request_id=get_request_id(request),
                outcome="denied",
                details={"approval_id": str(approval.id)},
            )
        )
        await session.commit()
        return ApprovalDecisionResponse(
            approval_id=approval.id,
            status="rejected",
            capability_id=approval.capability_id,
            ui_actions=[],
            message="Action rejected and will not execute.",
        )

    caps = list((await session.execute(select(Capability).where(Capability.status == "active"))).scalars().all())
    cap = next((c for c in caps if c.capability_id == approval.capability_id), None)
    if cap is None:
        approval.status = "expired"
        await session.commit()
        raise NotFoundError("Capability is no longer active.", code="CAPABILITY_INACTIVE")

    # Re-verify permissions even after human approval!
    decision = evaluate_execution_policy(
        caps,
        capability_id=cap.capability_id,
        expected_version=cap.version,
        arguments=approval.proposed_arguments or {},
        user_permissions=_role_permissions(profile.role),
        current_page="/dashboard",
        bypass_confirmation=True,
    )
    domain_result: dict | None = None
    if decision.allowed and decision.action_type in ("API_READ", "API_WRITE") and decision.handler_key:
        fn = DOMAIN_HANDLERS.get(decision.handler_key)
        if fn is not None:
            domain_result = await fn(
                session=session,
                user_id=profile.id,
                arguments=approval.proposed_arguments or {},
                settings=settings,
            )

    approval.status = "executed" if decision.allowed else "rejected"
    session.add(
        AuditLog(
            user_id=profile.id,
            actor_type="agent",
            action="agent.approval.execute",
            resource_type="capability",
            resource_id=cap.capability_id,
            capability_id=cap.capability_id,
            request_id=get_request_id(request),
            outcome=decision.outcome,
            details={"approval_id": str(approval.id), "code": decision.code},
        )
    )
    await session.commit()
    if isinstance(domain_result, dict):
        notif_event = domain_result.pop("_notification_event", None)
        if notif_event is not None:
            await push_notification_event(notif_event)
    return ApprovalDecisionResponse(
        approval_id=approval.id,
        status=approval.status,
        capability_id=cap.capability_id,
        ui_actions=decision.ui_actions,
        domain_result=domain_result,
        message=decision.reason,
    )
