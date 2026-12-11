"""Reports generation, listing, download, and e-Challan draft PDF endpoints."""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import get_current_user, require_roles
from app.db.session import AsyncSessionLocal, get_db
from app.models.audit import ReportJob
from app.models.user import User, UserRole
from app.services.audit_service import record_audit
from app.services.report_service import (
    build_challan_draft_pdf,
    generate_report_job_task,
)

router = APIRouter(tags=["reports"])
OperatorDep = Depends(require_roles(UserRole.ADMIN, UserRole.OPERATOR))
ViewerDep = Depends(get_current_user)


class ReportGenerateRequest(BaseModel):
    """Parameters to enqueue a PDF/CSV/XLSX summary report."""

    report_type: Literal["daily", "weekly", "monthly", "custom"] = "daily"
    date_from: datetime | None = None
    date_to: datetime | None = None
    camera_ids: list[uuid.UUID] = Field(default_factory=list)
    violation_codes: list[str] = Field(default_factory=list)
    format: Literal["pdf", "csv", "xlsx"] = "pdf"


class ReportJobRead(BaseModel):
    """Report job status & metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_type: str
    format: str
    status: str
    file_size: int | None
    error_message: str | None
    completed_at: datetime | None
    created_at: datetime


@router.post(
    "/reports/generate",
    response_model=ReportJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate traffic report (PDF/CSV/XLSX)",
)
async def generate_report(
    payload: ReportGenerateRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    actor: User = OperatorDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportJobRead:
    job = ReportJob(
        report_type=payload.report_type,
        format=payload.format,
        status="queued",
        parameters={
            "date_from": payload.date_from.isoformat() if payload.date_from else None,
            "date_to": payload.date_to.isoformat() if payload.date_to else None,
            "camera_ids": [str(c) for c in payload.camera_ids],
            "violation_codes": payload.violation_codes,
        },
        generated_by=actor.id,
    )
    db.add(job)
    await db.flush()
    await record_audit(
        db,
        user_id=actor.id,
        action="report.generated",
        entity_type="report",
        entity_id=str(job.id),
        request=request,
        metadata={"type": payload.report_type, "format": payload.format},
    )
    await db.commit()
    await db.refresh(job)

    session_factory = getattr(request.app.state, "session_factory", AsyncSessionLocal)
    background_tasks.add_task(
        generate_report_job_task, job.id, session_factory, settings=settings
    )
    return ReportJobRead.model_validate(job)


@router.get(
    "/reports", response_model=list[ReportJobRead], summary="List generated reports"
)
async def list_reports(
    _: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> list[ReportJobRead]:
    rows = (
        (
            await db.execute(
                select(ReportJob).order_by(ReportJob.created_at.desc()).limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [ReportJobRead.model_validate(r) for r in rows]


@router.get("/reports/{report_id}/download", summary="Download generated report file")
async def download_report(
    report_id: uuid.UUID,
    request: Request,
    actor: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    job = await db.get(ReportJob, report_id)
    if job is None or not job.storage_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not ready"
        )
    path = Path(job.storage_path)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report file missing"
        )

    await record_audit(
        db,
        user_id=actor.id,
        action="report.downloaded",
        entity_type="report",
        entity_id=str(report_id),
        request=request,
    )
    await db.commit()

    media_map = {
        "pdf": "application/pdf",
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    return FileResponse(
        path=path,
        media_type=media_map.get(job.format, "application/octet-stream"),
        filename=f"trafficeye_{job.report_type}_{str(job.id)[:8]}.{job.format}",
    )


@router.get(
    "/violations/{violation_id}/challan",
    summary="Download single-violation e-Challan draft PDF",
)
async def download_challan_draft(
    violation_id: uuid.UUID,
    request: Request,
    actor: User = ViewerDep,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    pdf_bytes = await build_challan_draft_pdf(db, violation_id, settings=settings)
    if pdf_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found"
        )

    await record_audit(
        db,
        user_id=actor.id,
        action="challan.draft_downloaded",
        entity_type="violation",
        entity_id=str(violation_id),
        request=request,
    )
    await db.commit()

    filename = f"challan_draft_{str(violation_id)[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
