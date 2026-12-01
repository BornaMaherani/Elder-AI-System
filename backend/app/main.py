from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import Role
from app.db.session import get_session

app = FastAPI(title="Elder AI System")


@app.get("/health/db")
def database_health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    try:
        role_count = session.scalar(select(func.count()).select_from(Role))
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable.") from None
    if role_count != 3:
        raise HTTPException(503, "Initial role data is missing.")
    return {"status": "ok"}
