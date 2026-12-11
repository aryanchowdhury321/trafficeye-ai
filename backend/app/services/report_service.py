"""PDF, CSV, XLSX report generation and single-violation e-Challan draft PDF."""

import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
)
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.models.audit import ReportJob
from app.models.camera import Camera
from app.models.evidence import Evidence, EvidenceType
from app.models.violation import Violation, ViolationType
from app.storage.factory import get_storage_backend


def _fmt_ist(dt: datetime | None, tz_name: str) -> str:
    if dt is None:
        return "—"
    aware = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return aware.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M:%S IST")


def _compute_date_window(
    report_type: str,
    date_from: datetime | None,
    date_to: datetime | None,
) -> tuple[datetime, datetime]:
    now = datetime.now(UTC)
    if report_type == "daily":
        return (date_from or (now - timedelta(days=1))), (date_to or now)
    if report_type == "weekly":
        return (date_from or (now - timedelta(days=7))), (date_to or now)
    if report_type == "monthly":
        return (date_from or (now - timedelta(days=30))), (date_to or now)
    return (date_from or (now - timedelta(days=30))), (date_to or now)


def _write_pdf_report(
    dest: Path,
    *,
    title: str,
    rows: list[dict[str, Any]],
    date_from: datetime,
    date_to: datetime,
    tz_name: str,
) -> None:
    doc = SimpleDocTemplate(
        str(dest), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm
    )
    styles = getSampleStyleSheet()
    elements: list[Any] = []

    elements.append(Paragraph(f"TrafficEye AI — {title}", styles["Title"]))
    elements.append(
        Paragraph(
            f"Period: {_fmt_ist(date_from, tz_name)} to {_fmt_ist(date_to, tz_name)} "
            f"| Total Violations: {len(rows)}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 8 * mm))

    table_data = [
        ["Code", "Plate", "Vehicle", "Camera", "Detected (IST)", "Status", "Fine (INR)"]
    ]
    for r in rows[:250]:
        table_data.append(
            [
                str(r["violation_code"]),
                str(r["plate_number"] or "UNREADABLE"),
                str(r["vehicle_type"]),
                str(r["camera_name"])[:22],
                str(r["detected_at_ist"])[:19],
                str(r["status"]),
                f"{r['fine_amount']:.0f}",
            ]
        )

    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f8fafc")],
                ),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)


async def generate_report_job_task(
    report_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings | None = None,
) -> None:
    """Background task generating PDF, CSV, or XLSX violation summary report."""
    cfg = settings or get_settings()
    reports_dir = Path(cfg.reports_dir).resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)

    async with session_factory() as db:
        job = await db.get(ReportJob, report_id)
        if job is None:
            return
        job.status = "processing"
        await db.commit()

        params = job.parameters or {}
        d_from_raw = params.get("date_from")
        d_to_raw = params.get("date_to")
        d_from, d_to = _compute_date_window(
            job.report_type,
            datetime.fromisoformat(d_from_raw) if d_from_raw else None,
            datetime.fromisoformat(d_to_raw) if d_to_raw else None,
        )

        stmt = select(Violation).where(
            Violation.detected_at >= d_from,
            Violation.detected_at <= d_to,
        )
        cam_ids = params.get("camera_ids") or []
        if cam_ids:
            stmt = stmt.where(
                Violation.camera_id.in_([uuid.UUID(str(c)) for c in cam_ids])
            )
        v_codes = params.get("violation_codes") or []
        if v_codes:
            stmt = stmt.where(
                Violation.violation_code.in_([str(c).upper() for c in v_codes])
            )

        viols = (
            (await db.execute(stmt.order_by(Violation.detected_at.desc())))
            .scalars()
            .all()
        )
        cams = (await db.execute(select(Camera))).scalars().all()
        cam_map = {c.id: c.name for c in cams}

        rows = [
            {
                "id": str(v.id),
                "violation_code": v.violation_code,
                "plate_number": v.plate_number or "UNREADABLE",
                "vehicle_type": v.vehicle_type,
                "camera_name": cam_map.get(v.camera_id, str(v.camera_id)),
                "detected_at_ist": _fmt_ist(v.detected_at, cfg.timezone),
                "confidence": round(v.confidence, 3),
                "signal_state": v.signal_state_at_event or "",
                "status": v.status.value,
                "fine_amount": float(v.fine_amount),
                "reason": str((v.details or {}).get("reason", "")),
            }
            for v in viols
        ]

        try:
            ext = job.format.lower()
            out_path = reports_dir / f"report_{job.id}.{ext}"
            df = pd.DataFrame(rows)
            if df.empty:
                df = pd.DataFrame(
                    columns=[
                        "id",
                        "violation_code",
                        "plate_number",
                        "vehicle_type",
                        "camera_name",
                        "detected_at_ist",
                        "confidence",
                        "signal_state",
                        "status",
                        "fine_amount",
                        "reason",
                    ]
                )

            if ext == "csv":
                df.to_csv(out_path, index=False)
            elif ext == "xlsx":
                with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
                    df.to_excel(writer, sheet_name="Violations", index=False)
                    summary_df = (
                        df.groupby("violation_code", as_index=False)["fine_amount"].agg(
                            count="count", total_fine="sum"
                        )
                        if not df.empty
                        else pd.DataFrame(
                            columns=["violation_code", "count", "total_fine"]
                        )
                    )
                    summary_df.to_excel(writer, sheet_name="Summary", index=False)
            else:
                _write_pdf_report(
                    out_path,
                    title=f"{job.report_type.capitalize()} Traffic Violation Report",
                    rows=rows,
                    date_from=d_from,
                    date_to=d_to,
                    tz_name=cfg.timezone,
                )

            job.status = "completed"
            job.storage_path = str(out_path)
            job.file_size = out_path.stat().st_size
            job.completed_at = datetime.now(UTC)
            await db.commit()
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            await db.commit()


async def build_challan_draft_pdf(
    db: AsyncSession,
    violation_id: uuid.UUID,
    *,
    settings: Settings | None = None,
) -> bytes | None:
    """Generate a single-violation system-generated draft e-Challan PDF in memory."""
    cfg = settings or get_settings()
    v = await db.get(Violation, violation_id)
    if v is None:
        return None

    cam = await db.get(Camera, v.camera_id)
    vtype = (
        await db.execute(
            select(ViolationType).where(ViolationType.code == v.violation_code)
        )
    ).scalar_one_or_none()
    evs = (
        (await db.execute(select(Evidence).where(Evidence.violation_id == v.id)))
        .scalars()
        .all()
    )
    storage = get_storage_backend(cfg)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm)
    styles = getSampleStyleSheet()
    elements: list[Any] = []

    elements.append(
        Paragraph("TRAFFICEYE AI — DRAFT e-CHALLAN NOTICE", styles["Title"])
    )
    elements.append(
        Paragraph(
            "<b>SYSTEM-GENERATED DRAFT — NOT A LEGAL DOCUMENT. FOR INTERNAL REVIEW ONLY.</b>",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 6 * mm))

    info_rows = [
        ["Violation Reference", str(v.id)],
        [
            "Offence",
            f"{vtype.display_name if vtype else v.violation_code} ({v.violation_code})",
        ],
        [
            "Registration Plate",
            v.plate_number or "UNREADABLE (Manual Verification Needed)",
        ],
        ["Vehicle Class", v.vehicle_type.title()],
        ["Detected Time (IST)", _fmt_ist(v.detected_at, cfg.timezone)],
        [
            "Camera / Location",
            f"{cam.name if cam else v.camera_id} — {cam.location_name if cam else ''}",
        ],
        ["Signal State", v.signal_state_at_event or "N/A"],
        ["AI Reason", str((v.details or {}).get("reason", "Automated rule trigger"))],
        ["Review Status", v.status.value.upper()],
        ["Proposed Fine Amount", f"INR {float(v.fine_amount):.2f}"],
    ]
    tbl = Table(info_rows, colWidths=[50 * mm, 125 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(tbl)
    elements.append(Spacer(1, 6 * mm))

    # Embed annotated snapshot & plate crop if available
    for target_type, label in (
        (EvidenceType.ANNOTATED_SNAPSHOT, "Annotated Evidence Snapshot"),
        (EvidenceType.PLATE_CROP, "Licence Plate Crop"),
    ):
        ev = next((e for e in evs if e.type == target_type), None)
        if ev is not None:
            try:
                img_bytes = storage.read_bytes(ev.storage_path)
                img_stream = io.BytesIO(img_bytes)
                elements.append(
                    Paragraph(
                        f"<b>{label}</b> (SHA-256: {ev.sha256[:24]}...)",
                        styles["Normal"],
                    )
                )
                elements.append(Spacer(1, 2 * mm))
                w_mm = (
                    150 * mm
                    if target_type == EvidenceType.ANNOTATED_SNAPSHOT
                    else 65 * mm
                )
                h_mm = (
                    84 * mm
                    if target_type == EvidenceType.ANNOTATED_SNAPSHOT
                    else 25 * mm
                )
                elements.append(RLImage(img_stream, width=w_mm, height=h_mm))
                elements.append(Spacer(1, 4 * mm))
            except Exception:
                pass

    elements.append(Spacer(1, 4 * mm))
    elements.append(
        Paragraph(
            "<b>Evidence Tamper-Verification Hashes (SHA-256)</b>", styles["Normal"]
        )
    )
    for e in evs:
        elements.append(
            Paragraph(
                f"• {e.type.value}: <font face='Courier' size='8'>{e.sha256}</font>",
                styles["Normal"],
            )
        )

    doc.build(elements)
    return buf.getvalue()
