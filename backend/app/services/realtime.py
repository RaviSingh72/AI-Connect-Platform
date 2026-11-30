import asyncio
from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket


class WorkspaceEventBroker:
    """In-process pub/sub hub for real-time workspace dashboard status updates."""

    def __init__(self) -> None:
        self._connections: dict[UUID, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, workspace_id: UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[workspace_id].add(websocket)

    async def disconnect(self, workspace_id: UUID, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[workspace_id].discard(websocket)

    async def broadcast(self, workspace_id: UUID, event_type: str, payload: dict) -> None:
        async with self._lock:
            targets = list(self._connections.get(workspace_id, set()))
        message = {"type": event_type, "workspace_id": str(workspace_id), "payload": payload}
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections[workspace_id].discard(ws)


event_broker = WorkspaceEventBroker()
