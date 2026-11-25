"""DailyAI API entrypoint."""

import os
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, FastAPI, Response, status

from api.db import check_db
from api.log_masking import configure_logging
from api.routers import digests, study

configure_logging(
    os.environ.get("LOG_LEVEL") or "INFO",
    capture=("uvicorn", "uvicorn.error", "uvicorn.access"),
)

app = FastAPI(title="DailyAI API")
app.include_router(digests.router)
app.include_router(study.router)


def get_db_checker() -> Callable[[], bool]:
    return check_db


@app.get("/health")
def health(
    response: Response,
    db_checker: Annotated[Callable[[], bool], Depends(get_db_checker)],
) -> dict[str, str]:
    if db_checker():
        return {"status": "ok", "db": "ok"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "degraded", "db": "error"}
