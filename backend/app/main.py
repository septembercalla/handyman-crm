import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm.exc import StaleDataError

from app.config import settings
from app.routers import (
    auth,
    customers,
    dashboard,
    handyman_documents,
    handymen,
    lead_attachments,
    leads,
    mobile,
    operations,
    payroll,
    schedule,
    task_media,
    task_receipts,
    tasks,
    trips,
    users,
)
from app.services.storage import StorageError

logging.basicConfig(level=logging.INFO)

API_PREFIX = "/api/v1"

app = FastAPI(
    title="Handyman CRM API",
    description="Dispatcher console backend — tasks, handymen, customers, schedule.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url=None,
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,  # required for the httpOnly auth cookies
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StaleDataError)
async def stale_write_handler(_: Request, exc: StaleDataError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "Record changed; refresh and retry"})


@app.exception_handler(StorageError)
async def storage_error_handler(_: Request, exc: StorageError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


for router in (auth.router, users.router, tasks.router, handymen.router, customers.router):
    app.include_router(router, prefix=API_PREFIX)
app.include_router(handyman_documents.router, prefix=API_PREFIX)
app.include_router(schedule.router, prefix=API_PREFIX)
app.include_router(dashboard.router, prefix=API_PREFIX)
app.include_router(payroll.router, prefix=API_PREFIX)
app.include_router(leads.router, prefix=API_PREFIX)
app.include_router(lead_attachments.router, prefix=API_PREFIX)
app.include_router(operations.router, prefix=API_PREFIX)
app.include_router(mobile.router, prefix=API_PREFIX)
app.include_router(trips.router, prefix=API_PREFIX)
app.include_router(task_receipts.router, prefix=API_PREFIX)
app.include_router(task_media.router, prefix=API_PREFIX)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    return {"service": "handyman-crm-api", "docs": "/docs"}
