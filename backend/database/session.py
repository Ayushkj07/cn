from typing import Generator

from fastapi import Depends, HTTPException, status
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.core.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


_engine_cache = {}
_sessionmaker_cache = {}


def get_engine(database_url: str):
    if database_url not in _engine_cache:
        connect_args = {}
        if database_url.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        _engine_cache[database_url] = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    return _engine_cache[database_url]


def get_session_factory(database_url: str):
    if database_url not in _sessionmaker_cache:
        engine = get_engine(database_url)
        _sessionmaker_cache[database_url] = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )
    return _sessionmaker_cache[database_url]


def get_db(settings: Settings = Depends(get_settings)) -> Generator[Session, None, None]:
    if not settings.is_database_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL database is not configured. Set DATABASE_URL in your backend .env file.",
        )
    SessionLocal = get_session_factory(settings.effective_database_url)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
