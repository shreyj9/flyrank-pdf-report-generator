from __future__ import annotations

import os
import socket
import time
import traceback
from pathlib import Path

from database import (
    claim_next_report,
    initialize_database,
    mark_report_succeeded,
    query_report_data,
    recover_stale_reports,
    schedule_report_retry_or_fail,
)
from report_generator import generate_report_pdf

POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "1"))
DELAY_SECONDS = float(os.getenv("REPORT_DELAY_SECONDS", "1"))
STALE_SECONDS = int(os.getenv("REPORT_STALE_SECONDS", "30"))
ARTIFACT_DIR = Path(os.getenv("ARTIFACT_DIR", "artifacts"))
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def process_one_report() -> bool:
    report = claim_next_report(WORKER_ID)
    if report is None:
        return False

    report_id = str(report["id"])
    request = report["request"]
    try:
        simulate_failures = int(request.get("simulate_failures", 0))
        if int(report["attempts"]) <= simulate_failures:
            raise RuntimeError(f"Simulated report failure on attempt {report['attempts']}")

        time.sleep(DELAY_SECONDS)
        data = query_report_data(request.get("start_date"), request.get("end_date"))
        artifact_name = f"sales-report-{report_id}.pdf"
        generate_report_pdf(
            output_path=ARTIFACT_DIR / artifact_name,
            title=str(request.get("title") or "Sales Performance Report"),
            report_id=report_id,
            start_date=request.get("start_date"),
            end_date=request.get("end_date"),
            data=data,
        )
        mark_report_succeeded(report_id, artifact_name)
        print(f"report={report_id} status=succeeded attempts={report['attempts']} artifact={artifact_name}", flush=True)
    except Exception as exc:  # pragma: no cover - integration behavior
        message = f"{type(exc).__name__}: {exc}"
        new_status = schedule_report_retry_or_fail(report, message)
        print(f"report={report_id} status={new_status} attempts={report['attempts']} error={message}", flush=True)
        traceback.print_exc()
    return True


def main() -> None:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    initialize_database()
    print(f"worker={WORKER_ID} status=ready", flush=True)
    last_recovery = 0.0

    while True:
        now = time.monotonic()
        if now - last_recovery >= max(5, POLL_SECONDS):
            recovered = recover_stale_reports(STALE_SECONDS)
            if recovered:
                print(f"worker={WORKER_ID} recovered_stale={recovered}", flush=True)
            last_recovery = now

        if not process_one_report():
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
