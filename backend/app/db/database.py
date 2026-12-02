from datetime import timezone

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.core.config import settings


class UtcDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("A timezone-aware datetime is required.")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

def build_engine(url: str):
    database_url = make_url(url)
    if database_url.drivername == "postgresql":
        database_url = database_url.set(drivername="postgresql+psycopg")
    connection_options = (
        {"check_same_thread": False} if database_url.get_backend_name() == "sqlite" else {}
    )
    db_engine = create_engine(
        database_url, connect_args=connection_options, pool_pre_ping=True, hide_parameters=True
    )
    if database_url.get_backend_name() == "sqlite":
        event.listen(db_engine, "connect", _enable_foreign_keys)
    return db_engine


def _enable_foreign_keys(connection, _record):
    connection.execute("PRAGMA foreign_keys=ON")


engine = build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
