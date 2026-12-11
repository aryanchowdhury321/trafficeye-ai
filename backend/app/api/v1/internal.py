"""Internal worker-to-backend event and live frame relay endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.events.ws_manager import get_event_bus, ws_manager

router = APIRouter(prefix="/internal", tags=["internal"])


class InternalEventPayload(BaseModel):
    """Event published by child worker processes."""

    event_type: str
    payload: dict[str, Any]


def verify_internal_token(
    x_internal_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Verify internal worker authentication header."""
    if not x_internal_token or x_internal_token != settings.internal_api_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid internal token"
        )


@router.post(
    "/events", dependencies=[Depends(verify_internal_token)], include_in_schema=False
)
async def publish_internal_event(body: InternalEventPayload) -> dict[str, str]:
    """Receive an event from an AI worker process and publish on the EventBus."""
    await get_event_bus().publish(body.event_type, body.payload)
    return {"status": "accepted"}


@router.post(
    "/frames/{camera_id}",
    dependencies=[Depends(verify_internal_token)],
    include_in_schema=False,
)
async def push_internal_frame(camera_id: str, request: Request) -> dict[str, str]:
    """Receive annotated JPEG frame bytes from a camera worker and relay to live subscribers."""
    jpeg_bytes = await request.body()
    if jpeg_bytes:
        await ws_manager.push_camera_frame(camera_id, jpeg_bytes)
    return {"status": "ok"}
