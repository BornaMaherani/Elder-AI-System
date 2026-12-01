from alembic import context

from app.core.config import settings
from app.db.database import Base, engine
from app.models import domain  # Register the application's models on Base.metadata.


if context.is_offline_mode():
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            # The sqlite3 driver's legacy transaction mode skips BEGIN for DDL.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(251465151)")
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
