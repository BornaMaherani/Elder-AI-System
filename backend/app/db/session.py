import os
from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.orm import Session, sessionmaker


def database_url() -> str:
    return os.environ.get("DATABASE_URL", "sqlite:///./elder_ai.db")


def build_engine(url: str) -> Engine:
    parsed_url = make_url(url)
    if parsed_url.drivername == "postgresql":
        parsed_url = parsed_url.set(drivername="postgresql+psycopg")

    engine = create_engine(parsed_url, pool_pre_ping=True)
    if parsed_url.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _configure_sqlite)
        event.listen(engine, "begin", _begin_sqlite_transaction)
    return engine


def _configure_sqlite(connection, _record) -> None:
    connection.isolation_level = None
    connection.execute("PRAGMA foreign_keys = ON")


def _begin_sqlite_transaction(connection: Connection) -> None:
    connection.exec_driver_sql("BEGIN")


SessionLocal = sessionmaker(bind=build_engine(database_url()))


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
