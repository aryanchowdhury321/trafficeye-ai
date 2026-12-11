"""Authentication endpoints: login, refresh, logout, and current user."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_login_rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.schemas.common import MessageResponse
from app.schemas.user import UserRead
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_login_rate_limit)],
    summary="Authenticate user and issue JWT tokens",
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify email/password credentials and return access + refresh tokens."""
    result = await db.execute(
        select(User).where(User.email == payload.email.lower().strip())
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    user.last_login_at = datetime.now(UTC)
    await record_audit(
        db,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=str(user.id),
        request=request,
        metadata={"email": user.email, "role": user.role.value},
    )
    await db.commit()
    await db.refresh(user)

    return TokenResponse(
        access_token=create_access_token(
            str(user.id), user.role.value, settings=settings
        ),
        refresh_token=create_refresh_token(
            str(user.id), user.role.value, settings=settings
        ),
        expires_in=settings.jwt_access_ttl_min * 60,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/refresh", response_model=TokenResponse, summary="Rotate access & refresh tokens"
)
async def refresh_token(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Validate refresh token and issue a fresh token pair."""
    decoded = decode_token(
        payload.refresh_token, expected_type="refresh", settings=settings
    )
    try:
        user_id = uuid.UUID(str(decoded["sub"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token subject",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    return TokenResponse(
        access_token=create_access_token(
            str(user.id), user.role.value, settings=settings
        ),
        refresh_token=create_refresh_token(
            str(user.id), user.role.value, settings=settings
        ),
        expires_in=settings.jwt_access_ttl_min * 60,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/logout", response_model=MessageResponse, summary="Log out current session"
)
async def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Record user logout event in audit logs (stateless JWT client discards tokens)."""
    await record_audit(
        db,
        user_id=current_user.id,
        action="auth.logout",
        entity_type="user",
        entity_id=str(current_user.id),
        request=request,
    )
    await db.commit()
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserRead, summary="Get authenticated user profile")
async def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the currently authenticated user's profile."""
    return UserRead.model_validate(current_user)
