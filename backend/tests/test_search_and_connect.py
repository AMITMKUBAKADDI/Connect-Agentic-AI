"""Tests for simple indexed student search and safe send_connection_request capability."""

from __future__ import annotations

from uuid import uuid4

from app.agent.checkpointer import AsyncCompatiblePostgresSaver
from app.agent.discovery import rank_capabilities
from app.agent.policy import build_ui_actions_for_capability
from app.agent.tools import build_execute_capability_tool
from app.db.models.agent import Capability
from app.db.models.profile import Profile
from app.services.realtime_manager import RealtimeManager
from app.services.user_connection_service import compute_pair_college_status


def test_compute_pair_college_status_enforces_college_first():
    rvce = uuid4()
    other = uuid4()

    assert compute_pair_college_status(
        Profile(id=uuid4(), email="a@x.com", college_id=rvce),
        Profile(id=uuid4(), email="b@x.com", college_id=rvce),
    ) == "MATCHED"

    assert compute_pair_college_status(
        Profile(id=uuid4(), email="a@x.com", college_id=rvce),
        Profile(id=uuid4(), email="b@x.com", college_id=other),
    ) == "COLLEGE_MISMATCH"

    assert compute_pair_college_status(
        Profile(id=uuid4(), email="a@x.com", college_id=rvce),
        Profile(id=uuid4(), email="b@x.com", college_id=None),
    ) == "COLLEGE_UNVERIFIED"


async def test_async_compatible_postgres_saver_delegates_to_sync(monkeypatch):
    saver = AsyncCompatiblePostgresSaver.__new__(AsyncCompatiblePostgresSaver)
    called: list[str] = []

    monkeypatch.setattr(saver, "get_tuple", lambda cfg: (called.append("get_tuple") or None))
    monkeypatch.setattr(saver, "put", lambda cfg, cp, md, nv: (called.append("put") or cfg))
    monkeypatch.setattr(saver, "put_writes", lambda cfg, writes, task_id, task_path="": called.append("put_writes"))
    monkeypatch.setattr(saver, "list", lambda cfg, **kw: (called.append("list") or []))
    monkeypatch.setattr(saver, "delete_thread", lambda tid: called.append("delete_thread"))

    assert await saver.aget_tuple({}) is None
    assert await saver.aput({}, {}, {}, {}) == {}
    await saver.aput_writes({}, [], "t1")
    assert [x async for x in saver.alist({})] == []
    await saver.adelete_thread("thread-1")
    assert called == ["get_tuple", "put", "put_writes", "list", "delete_thread"]


async def test_api_read_auto_navigates_when_on_different_route():
    cap = Capability(
        capability_id="networking.list_already_connected",
        name="List Already-Connected Students",
        description="Return connected users and students.",
        module="connections",
        page="connections",
        route_path="/connections",
        action_type="API_READ",
        target="connections.already_connected",
        handler_key="list_already_connected",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        required_permissions=["networking:read"],
        keywords=["connected"],
        requires_confirmation=False,
        risk_level="low",
        status="active",
        version=1,
    )
    # Cross-route (/reports -> /connections): emits NAVIGATE action
    cross = build_ui_actions_for_capability(cap, current_page="/reports", arguments={})
    assert len(cross) == 1
    assert cross[0]["action_type"] == "NAVIGATE"
    assert cross[0]["route_path"] == "/connections"

    # Same-route (/connections -> /connections): skips redundant NAVIGATE
    same = build_ui_actions_for_capability(cap, current_page="/connections", arguments={})
    assert same == []


async def test_discovery_filters_unrelated_queries_and_finds_signout():
    caps = [
        Capability(
            capability_id="dashboard.open",
            name="Open Dashboard",
            description="Open the main dashboard page to view stats.",
            module="dashboard",
            page="dashboard",
            route_path="/dashboard",
            action_type="NAVIGATE",
            target="/dashboard",
            component_id="dashboard-page",
            keywords=["dashboard", "home", "stats"],
            required_permissions=["ui:navigate"],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=1,
        ),
        Capability(
            capability_id="auth.sign_out",
            name="Sign Out",
            description="Open the Sign Out confirmation dialog.",
            module="auth",
            page="global",
            route_path=None,
            action_type="OPEN_MODAL",
            target="sign_out_confirm",
            component_id="sign-out-modal",
            keywords=["sign out", "logout", "sign off"],
            required_permissions=["ui:navigate"],
            requires_confirmation=False,
            risk_level="medium",
            status="active",
            version=1,
        ),
    ]

    # Unrelated query with filler words ("I want to open ...") MUST return [] — NOT dashboard.open!
    unrelated = rank_capabilities(
        caps,
        query="I want to open delete database page",
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    assert unrelated == []

    # Sign out query matches auth.sign_out first
    found = rank_capabilities(
        caps,
        query="I want to sign out",
        user_permissions=["ui:navigate"],
        current_page="/dashboard",
    )
    assert len(found) == 1
    assert found[0]["capability_id"] == "auth.sign_out"

    # Global OPEN_MODAL (route_path=None) emits ONLY OPEN_MODAL — NO NAVIGATE!
    actions = build_ui_actions_for_capability(caps[1], current_page="/dashboard", arguments={})
    assert len(actions) == 1
    assert actions[0]["action_type"] == "OPEN_MODAL"
    assert actions[0]["target"] == "sign_out_confirm"
    assert actions[0]["component_id"] == "sign-out-modal"


async def test_profile_update_capability_blocks_email_role_and_pauses():
    cap = Capability(
        capability_id="profile.update",
        name="Update My Profile",
        description="Update editable profile fields.",
        module="settings",
        page="settings",
        route_path="/settings",
        action_type="API_WRITE",
        target="profile.update",
        handler_key="update_profile",
        input_schema={
            "type": "object",
            "properties": {
                "full_name": {"type": "string", "minLength": 1, "maxLength": 160},
                "college_name": {"type": "string", "maxLength": 200},
                "department": {"type": "string", "maxLength": 120},
                "graduation_year": {"type": "integer", "minimum": 1960, "maximum": 2040},
                "linkedin_profile_url": {"type": "string", "maxLength": 300},
            },
            "additionalProperties": False,
        },
        required_permissions=["ui:read"],
        keywords=["update profile", "change branch", "set college"],
        requires_confirmation=True,
        risk_level="medium",
        status="active",
        version=1,
    )

    called: list[dict] = []

    async def fake_runner(_handler_key: str, args: dict) -> dict:
        called.append(args)
        return {"handler": "update_profile", "status": "UPDATED", "updated_fields": sorted(args.keys())}

    tool = build_execute_capability_tool(
        capabilities=[cap],
        user_permissions=["ui:read"],
        current_page="/settings",
        domain_runner=fake_runner,
    )

    # Modifying role or email is strictly rejected by JSON Schema
    for forbidden in ({"role": "admin"}, {"email": "hacker@x.com"}):
        res = await tool.ainvoke(
            {"capability_id": "profile.update", "expected_version": 1, "arguments": forbidden}
        )
        assert res["outcome"] == "denied"
        assert res["code"] == "INVALID_ARGUMENTS"

    # Valid edit pauses for explicit user Approve click (never auto-writes!)
    paused = await tool.ainvoke(
        {
            "capability_id": "profile.update",
            "expected_version": 1,
            "arguments": {"department": "ISE", "graduation_year": 2026},
        }
    )
    assert paused["outcome"] == "pending_approval"
    assert called == []

    # Discover finds profile.update from natural prompt
    hits = rank_capabilities([cap], query="update my branch and college", user_permissions=["ui:read"])
    assert len(hits) == 1
    assert hits[0]["capability_id"] == "profile.update"


async def test_realtime_manager_presence_and_targeted_delivery():
    mgr = RealtimeManager()
    u1, u2 = uuid4(), uuid4()

    class FakeWS:
        def __init__(self, fail: bool = False):
            self.accepted = False
            self.sent: list[dict] = []
            self.fail = fail

        async def accept(self):
            self.accepted = True

        async def send_json(self, payload: dict):
            if self.fail:
                raise RuntimeError("socket closed")
            self.sent.append(payload)

    ws1a, ws1b, ws2 = FakeWS(), FakeWS(), FakeWS()
    await mgr.connect(u1, ws1a)
    await mgr.connect(u1, ws1b)
    await mgr.connect(u2, ws2)

    assert sorted(mgr.online_user_ids()) == sorted([str(u1), str(u2)])

    # Targeted notification reaches BOTH tabs of u1, NOT u2
    delivered = await mgr.send_to_user(u1, {"type": "notification.created", "notification": {"title": "Hi"}})
    assert delivered == 2
    assert any(m["type"] == "notification.created" for m in ws1a.sent)
    assert any(m["type"] == "notification.created" for m in ws1b.sent)
    assert not any(m["type"] == "notification.created" for m in ws2.sent)

    # Disconnecting ONE tab keeps u1 online until last tab closes
    await mgr.disconnect(u1, ws1a)
    assert mgr.is_online(u1) is True
    await mgr.disconnect(u1, ws1b)
    assert mgr.is_online(u1) is False
    assert mgr.online_user_ids() == [str(u2)]


async def test_search_tool_executes_and_connect_tool_requires_approval():
    caps = [
        Capability(
            capability_id="networking.search_students",
            name="Search Students by Name",
            description="Search the user's extracted students by name.",
            module="search",
            page="search",
            route_path="/search",
            action_type="API_READ",
            target="students.search",
            handler_key="search_students",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 120},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            required_permissions=["networking:read"],
            keywords=["search", "find"],
            requires_confirmation=False,
            risk_level="low",
            status="active",
            version=3,
        ),
        Capability(
            capability_id="networking.send_connection_request",
            name="Prepare / Send Safe Connection Request",
            description="Prepare REQUEST_PENDING after college-first validation.",
            module="connections",
            page="connections",
            route_path="/connections",
            action_type="API_WRITE",
            target="connections.send_request",
            handler_key="send_connection_request",
            input_schema={
                "type": "object",
                "properties": {"student_name": {"type": "string"}},
                "additionalProperties": False,
            },
            required_permissions=["networking:read"],
            keywords=["connect"],
            requires_confirmation=True,
            risk_level="high",
            status="active",
            version=1,
        ),
    ]

    called: list[tuple[str, dict]] = []

    async def fake_runner(handler_key: str, args: dict) -> dict:
        called.append((handler_key, args))
        return {"handler": handler_key, "query": args.get("query", ""), "count": 0, "results": []}

    tool = build_execute_capability_tool(
        capabilities=caps,
        user_permissions=["networking:read"],
        current_page="/search",
        domain_runner=fake_runner,
    )

    # Search runs directly (API_READ) with only query (no mode knob!)
    res_search = await tool.ainvoke(
        {
            "capability_id": "networking.search_students",
            "expected_version": 3,
            "arguments": {"query": "Rahul"},
        }
    )
    assert res_search["outcome"] == "success"
    assert res_search["domain_result"]["query"] == "Rahul"
    assert called == [("search_students", {"query": "Rahul"})]

    # Unexpected extra arguments (like old `mode`) are rejected by JSON Schema
    res_bad = await tool.ainvoke(
        {
            "capability_id": "networking.search_students",
            "expected_version": 3,
            "arguments": {"query": "Rahul", "mode": "binary"},
        }
    )
    assert res_bad["outcome"] == "denied"
    assert res_bad["code"] == "INVALID_ARGUMENTS"

    # Connect request MUST pause for explicit human approval!
    res_conn = await tool.ainvoke(
        {
            "capability_id": "networking.send_connection_request",
            "expected_version": 1,
            "arguments": {"student_name": "Rahul Kumar"},
        }
    )
    assert res_conn["outcome"] == "pending_approval"
    assert len(called) == 1  # NOT executed without user clicking Approve!
