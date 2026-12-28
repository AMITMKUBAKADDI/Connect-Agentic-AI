"""In-memory WebSocket connection & online-presence manager (zero Redis, free-tier ready).

Designed for single-instance free hosting (e.g. Render Free Web Service):
- Supports multiple browser tabs per user (`dict[UUID, set[WebSocket]]`).
- Broadcasts `presence.update` with currently connected user IDs (UUIDs only — no PII).
- Pushes `notification.created` live when connected; offline users always get the
  persisted row from PostgreSQL `public.notifications` on next load/reconnect.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

import structlog
from fastapi import WebSocket

logger = structlog.get_logger(__name__)


class RealtimeManager:
    def __init__(self) -> None:
        self._connections: dict[UUID, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    def online_user_ids(self) -> list[str]:
        return sorted(str(uid) for uid, sockets in self._connections.items() if sockets)

    def is_online(self, user_id: UUID) -> bool:
        return bool(self._connections.get(user_id))

    async def connect(self, user_id: UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.setdefault(user_id, set()).add(websocket)
        logger.info("ws_connected", user_id=str(user_id), online_count=len(self._connections))
        # Send immediate snapshot to the newly connected socket, then broadcast to all
        await self._safe_send(websocket, {"type": "presence.update", "online_user_ids": self.online_user_ids()})
        await self.broadcast_presence()

    async def disconnect(self, user_id: UUID, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    self._connections.pop(user_id, None)
        logger.info("ws_disconnected", user_id=str(user_id), online_count=len(self._connections))
        await self.broadcast_presence()

    async def send_to_user(self, user_id: UUID, payload: dict[str, Any]) -> int:
        """Push a JSON event to all open tabs of a user. Returns delivered tab count."""
        async with self._lock:
            sockets = list(self._connections.get(user_id, set()))
        if not sockets:
            return 0

        delivered = 0
        dead: list[WebSocket] = []
        for ws in sockets:
            ok = await self._safe_send(ws, payload)
            if ok:
                delivered += 1
            else:
                dead.append(ws)
        if dead:
            async with self._lock:
                bucket = self._connections.get(user_id)
                if bucket is not None:
                    for ws in dead:
                        bucket.discard(ws)
                    if not bucket:
                        self._connections.pop(user_id, None)
        return delivered

    async def broadcast_presence(self) -> None:
        """Broadcast current online user IDs to all connected clients."""
        online = self.online_user_ids()
        payload = {"type": "presence.update", "online_user_ids": online}
        async with self._lock:
            all_targets = [(uid, ws) for uid, sockets in self._connections.items() for ws in sockets]

        dead: list[tuple[UUID, WebSocket]] = []
        for uid, ws in all_targets:
            ok = await self._safe_send(ws, payload)
            if not ok:
                dead.append((uid, ws))
        if dead:
            async with self._lock:
                for uid, ws in dead:
                    bucket = self._connections.get(uid)
                    if bucket is not None:
                        bucket.discard(ws)
                        if not bucket:
                            self._connections.pop(uid, None)

    @staticmethod
    async def _safe_send(ws: WebSocket, payload: dict[str, Any]) -> bool:
        try:
            await ws.send_json(payload)
            return True
        except Exception:  # noqa: BLE001
            return False


realtime_manager = RealtimeManager()
