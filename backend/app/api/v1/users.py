"""Admin-only user management endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, require_roles
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.audit_service import record_audit

router = APIRouter(prefix="/users", tags=["users"])
AdminDep = Depends(require_roles(UserRole.ADMIN))


@router.get(
    "", response_model=PaginatedResponse[UserRead], summary="List users (admin only)"
)
async def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[UserRead]:
    """Return paginated list of system users."""
    total = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    offset = (page - 1) * page_size
    rows = (
        (
            await db.execute(
                select(User)
                .order_by(User.created_at.desc())
                .offset(offset)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse[UserRead](
        items=[UserRead.model_validate(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create user (admin only)",
)
async def create_user(
    payload: UserCreate,
    request: Request,
    admin_user: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Create a new user account with assigned RBAC role."""
    email = payload.email.lower().strip()
    existing = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    await db.flush()
    await record_audit(
        db,
        user_id=admin_user.id,
        action="user.created",
        entity_type="user",
        entity_id=str(user.id),
        request=request,
        metadata={"email": user.email, "role": user.role.value},
    )
    await db.commit()
    await db.refresh(user)
    return UserRead.model_validate(user)


@router.get(
    "/{user_id}", response_model=UserRead, summary="Get user by ID (admin only)"
)
async def get_user(
    user_id: uuid.UUID,
    _: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Retrieve a single user by UUID."""
    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead, summary="Update user (admin only)")
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    request: Request,
    admin_user: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Update user name, role, active flag, or password."""
    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        if user.id == admin_user.id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate your own account",
            )
        user.is_active = payload.is_active
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)

    await record_audit(
        db,
        user_id=admin_user.id,
        action="user.updated",
        entity_type="user",
        entity_id=str(user.id),
        request=request,
        metadata=payload.model_dump(exclude_none=True, exclude={"password"}),
    )
    await db.commit()
    await db.refresh(user)
    return UserRead.model_validate(user)


@router.delete(
    "/{user_id}", response_model=MessageResponse, summary="Delete user (admin only)"
)
async def delete_user(
    user_id: uuid.UUID,
    request: Request,
    admin_user: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Delete a user account (cannot delete self)."""
    if user_id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )
    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    await db.delete(user)
    await record_audit(
        db,
        user_id=admin_user.id,
        action="user.deleted",
        entity_type="user",
        entity_id=str(user_id),
        request=request,
    )
    await db.commit()
    return MessageResponse(message="User deleted")
