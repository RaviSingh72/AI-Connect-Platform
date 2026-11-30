from uuid import UUID

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select

from app.core.security import decode_token, token_revocation_store
from app.db.models.workspace import WorkspaceMember
from app.db.session import get_session_factory
from app.services.realtime import event_broker

router = APIRouter(tags=["Realtime WebSocket"])


@router.websocket("/ws/workspaces/{workspace_id}/events")
async def workspace_events_ws(
    websocket: WebSocket,
    workspace_id: UUID,
    token: str = Query(...),
) -> None:
    try:
        payload = decode_token(token)
        if payload.get("type") != "access" or not payload.get("jti"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        if await token_revocation_store.is_revoked(payload["jti"]):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Acquire a short-lived session only for membership verification, then release immediately
    session_factory = get_session_factory()
    async with session_factory() as db:
        membership = await db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
                WorkspaceMember.is_active.is_(True),
            )
        )
    if membership is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await event_broker.connect(workspace_id, websocket)
    await websocket.send_json(
        {"type": "connected", "workspace_id": str(workspace_id), "role": membership.role.value}
    )
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        await event_broker.disconnect(workspace_id, websocket)
