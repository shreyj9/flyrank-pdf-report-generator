from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response, status
from fastapi.responses import FileResponse

from database import (
    create_or_get_report,
    database_is_healthy,
    get_report,
    initialize_database,
    list_report_alerts,
    list_reports,
    query_report_data,
)
from models import ReportCreate

ARTIFACT_DIR = Path(os.getenv("ARTIFACT_DIR", "artifacts")).resolve()


@asynccontextmanager
async def lifespan(_: FastAPI):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    initialize_database()
    yield


app = FastAPI(
    title="FlyRank PDF Report Generator",
    version="1.0.0",
    description=(
        "Query Postgres, generate PDF artifacts in a separate worker, and expose "
        "status plus download endpoints."
    ),
    lifespan=lifespan,
)


def public_report(report: dict[str, object]) -> dict[str, object]:
    result = dict(report)
    report_id = str(result["id"])
    result["status_url"] = f"/reports/{report_id}"
    result["download_url"] = (
        f"/reports/{report_id}/download" if result.get("status") == "succeeded" else None
    )
    return result


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": "FlyRank PDF Report Generator",
        "docs": "/docs",
        "create_report": "POST /reports",
        "report_status": "GET /reports/{report_id}",
    }


@app.get("/health")
def health() -> dict[str, str]:
    if not database_is_healthy():
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "database": "connected"}


@app.get("/data/summary")
def data_summary() -> dict[str, object]:
    data = query_report_data(None, None)
    return {
        "summary": data["summary"],
        "category_count": len(data["categories"]),
        "source_rows": len(data["orders"]),
    }


@app.post("/reports", status_code=status.HTTP_202_ACCEPTED)
def create_report(
    request: ReportCreate,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, object]:
    report, reused = create_or_get_report(
        title=request.title,
        start_date=request.start_date.isoformat() if request.start_date else None,
        end_date=request.end_date.isoformat() if request.end_date else None,
        max_attempts=request.max_attempts,
        simulate_failures=request.simulate_failures,
        idempotency_key=idempotency_key,
    )
    report_id = str(report["id"])
    response.headers["Location"] = f"/reports/{report_id}"
    return {
        "report_id": report_id,
        "status": report["status"],
        "status_url": f"/reports/{report_id}",
        "reused": reused,
    }


@app.get("/reports")
def reports(limit: int = 20) -> dict[str, object]:
    safe_limit = min(max(limit, 1), 100)
    rows = [public_report(row) for row in list_reports(safe_limit)]
    return {"count": len(rows), "reports": rows}


@app.get("/reports/{report_id}")
def report_status(report_id: str) -> dict[str, object]:
    report = get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return public_report(report)


@app.get("/reports/{report_id}/download")
def download_report(report_id: str) -> FileResponse:
    report = get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.get("status") != "succeeded" or not report.get("artifact_name"):
        raise HTTPException(status_code=409, detail="Report is not ready")

    artifact_name = Path(str(report["artifact_name"])).name
    artifact_path = ARTIFACT_DIR / artifact_name
    if not artifact_path.is_file():
        raise HTTPException(status_code=404, detail="Report artifact is missing")

    return FileResponse(
        path=artifact_path,
        media_type="application/pdf",
        filename=artifact_name,
    )


@app.get("/alerts")
def report_alerts() -> dict[str, object]:
    alerts = list_report_alerts()
    return {"count": len(alerts), "alerts": alerts}
