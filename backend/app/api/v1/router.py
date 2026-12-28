"""Aggregated API v1 router (Phase 1A + Phase 1B)."""

from fastapi import APIRouter

from app.api.v1 import audit, colleges, documents, matches, notifications, profile, students, user_connections
from app.api.v1.agent import agent_router, capabilities_router
from app.api.v1.connections import connections_router, jobs_router, reports_router

api_v1_router = APIRouter()
api_v1_router.include_router(profile.router)
api_v1_router.include_router(colleges.router)
api_v1_router.include_router(documents.router)
api_v1_router.include_router(students.router)
api_v1_router.include_router(matches.router)
api_v1_router.include_router(connections_router)
api_v1_router.include_router(user_connections.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(notifications.ws_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(capabilities_router)
api_v1_router.include_router(agent_router)
api_v1_router.include_router(audit.router)
