"""WebSocket endpoints for live events and annotated camera frame streaming."""

import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import AsyncSessionLocal
from app.events.ws_manager import ws_manager
from app.models.user import User

router = APIRouter(tags=["websockets"])


async def _authenticate_ws(websocket: WebSocket, token: str) -> User | None:
    if not token:
        return None
    settings = getattr(websocket.app.state, "settings", None) or get_settings()
    session_factory = getattr(websocket.app.state, "session_factory", AsyncSessionLocal)
    try:
        payload = decode_token(token, expected_type="access", settings=settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except Exception:
        return None
    async with session_factory() as db:
        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None or not user.is_active:
            return None
        return user


@router.websocket("/ws/events")
async def websocket_events(
    websocket: WebSocket, token: str = Query(default="")
) -> None:
    """Push real-time violation, camera status, stats, and video progress events."""
    user = await _authenticate_ws(websocket, token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect_events(websocket)
    try:
        while True:
            # Keep connection alive; ignore client pings/messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect_events(websocket)


@router.websocket("/ws/cameras/{camera_id}/frames")
async def websocket_camera_frames(
    websocket: WebSocket,
    camera_id: str,
    token: str = Query(default=""),
) -> None:
    """Stream base64-encoded annotated JPEG frames for a camera."""
    user = await _authenticate_ws(websocket, token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect_camera_frames(camera_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect_camera_frames(camera_id, websocket)
