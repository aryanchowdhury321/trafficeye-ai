"""Pytest fixtures for TrafficEye AI backend tests."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.seed import seed_defaults
from app.db.session import get_db
from app.main import create_app
from app.models.user import User, UserRole


@pytest.fixture()
async def test_app(tmp_path: Path):
    """Create an isolated FastAPI app backed by a temporary SQLite database."""
    db_path = tmp_path / "test.db"
    evidence_dir = tmp_path / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    test_settings = Settings(
        database_url=f"sqlite+aiosqlite:///{db_path}",
        evidence_dir=str(evidence_dir),
        upload_dir=str(tmp_path / "uploads"),
        reports_dir=str(tmp_path / "reports"),
        admin_email="admin@trafficeye.ai",
        admin_password="AdminPassword123!",
        jwt_secret="test-jwt-secret-key-at-least-32-chars",
    )

    engine = create_async_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async with session_factory() as db:
        await seed_defaults(db, settings=test_settings)
        db.add(
            User(
                full_name="Traffic Operator",
                email="operator@trafficeye.ai",
                password_hash=hash_password("OperatorPass123!"),
                role=UserRole.OPERATOR,
                is_active=True,
            )
        )
        db.add(
            User(
                full_name="Traffic Viewer",
                email="viewer@trafficeye.ai",
                password_hash=hash_password("ViewerPass123!"),
                role=UserRole.VIEWER,
                is_active=True,
            )
        )
        await db.commit()

    app = create_app(settings_override=test_settings)
    app.state.session_factory = session_factory

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    login_rate_limiter.reset()

    yield app

    await engine.dispose()


@pytest.fixture()
async def client(test_app) -> AsyncGenerator[AsyncClient, None]:
    """Return an async HTTPX test client."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
