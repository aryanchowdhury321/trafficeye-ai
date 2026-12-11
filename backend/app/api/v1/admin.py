"""System settings, violation fine table, and audit log admin endpoints."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog, SystemSetting
from app.models.user import User, UserRole
from app.models.violation import ViolationType
from app.schemas.common import PaginatedResponse
from app.services.audit_service import record_audit

router = APIRouter(tags=["admin"])
AdminDep = Depends(require_roles(UserRole.ADMIN))


class ViolationTypeSetting(BaseModel):
    """Configurable violation type fine & enable flag."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    display_name: str
    description: str
    default_fine: float
    severity: str
    is_enabled: bool


class SettingsBundle(BaseModel):
    """Combined system settings & violation fine schedule."""

    settings: dict[str, dict[str, Any]]
    violation_types: list[ViolationTypeSetting]


class SettingsUpdateRequest(BaseModel):
    """Admin settings update payload."""

    settings: dict[str, dict[str, Any]] = {}
    violation_fines: dict[str, float] = {}
    violation_enabled: dict[str, bool] = {}


class AuditLogRead(BaseModel):
    """Immutable audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    ip_address: str | None
    metadata_json: dict[str, Any]
    timestamp: datetime


@router.get(
    "/settings",
    response_model=SettingsBundle,
    summary="Get system settings (admin only)",
)
async def get_system_settings(
    _: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> SettingsBundle:
    rows = (await db.execute(select(SystemSetting))).scalars().all()
    vtypes = (
        (await db.execute(select(ViolationType).order_by(ViolationType.code)))
        .scalars()
        .all()
    )
    return SettingsBundle(
        settings={r.key: r.value for r in rows},
        violation_types=[
            ViolationTypeSetting(
                code=v.code,
                display_name=v.display_name,
                description=v.description,
                default_fine=float(v.default_fine),
                severity=v.severity,
                is_enabled=v.is_enabled,
            )
            for v in vtypes
        ],
    )


@router.put(
    "/settings",
    response_model=SettingsBundle,
    summary="Update system settings (admin only)",
)
async def update_system_settings(
    payload: SettingsUpdateRequest,
    request: Request,
    admin_user: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> SettingsBundle:
    for key, val in payload.settings.items():
        row = (
            await db.execute(select(SystemSetting).where(SystemSetting.key == key))
        ).scalar_one_or_none()
        if row is None:
            db.add(SystemSetting(key=key, value=val))
        else:
            row.value = {**row.value, **val}

    for code, fine in payload.violation_fines.items():
        vt = (
            await db.execute(select(ViolationType).where(ViolationType.code == code))
        ).scalar_one_or_none()
        if vt is not None:
            vt.default_fine = fine

    for code, enabled in payload.violation_enabled.items():
        vt = (
            await db.execute(select(ViolationType).where(ViolationType.code == code))
        ).scalar_one_or_none()
        if vt is not None:
            vt.is_enabled = enabled

    await record_audit(
        db,
        user_id=admin_user.id,
        action="settings.updated",
        entity_type="system_settings",
        request=request,
        metadata={"keys": list(payload.settings.keys())},
    )
    await db.commit()
    return await get_system_settings(_=admin_user, db=db)


@router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AuditLogRead],
    summary="List audit logs (admin only)",
)
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    action: str | None = None,
    entity_type: str | None = None,
    _: User = AdminDep,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogRead]:
    stmt = select(AuditLog)
    count_stmt = select(func.count()).select_from(AuditLog)
    if action:
        cond = AuditLog.action.ilike(f"%{action.strip()}%")
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if entity_type:
        cond_e = AuditLog.entity_type == entity_type.strip()
        stmt = stmt.where(cond_e)
        count_stmt = count_stmt.where(cond_e)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        (
            await db.execute(
                stmt.order_by(AuditLog.timestamp.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse[AuditLogRead](
        items=[AuditLogRead.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
