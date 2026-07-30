from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import uuid4

import requests
from pypdf import PdfReader

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
PROOF_PATH = Path("docs/report-job-proof.txt")
PDF_PROOF_PATH = Path("docs/generated-report-proof.pdf")


def require_status(response: requests.Response, expected: int, label: str) -> None:
    actual = response.status_code
    print(f"{label:<34} expected={expected} actual={actual}")
    if actual != expected:
        raise AssertionError(f"{label}: {response.text}")


def wait_for(report_id: str, expected: set[str], timeout: float = 45) -> dict[str, object]:
    deadline = time.time() + timeout
    latest: dict[str, object] = {}
    while time.time() < deadline:
        response = requests.get(f"{BASE_URL}/reports/{report_id}", timeout=5)
        require_status(response, 200, "poll report")
        latest = response.json()
        if str(latest.get("status")) in expected:
            return latest
        time.sleep(0.5)
    raise AssertionError(f"Timed out waiting for {expected}; latest={latest}")


def submit(payload: dict[str, object], key: str) -> tuple[dict[str, object], float]:
    started = time.perf_counter()
    response = requests.post(
        f"{BASE_URL}/reports",
        json=payload,
        headers={"Idempotency-Key": key},
        timeout=5,
    )
    elapsed = time.perf_counter() - started
    require_status(response, 202, "submit report")
    return response.json(), elapsed


def main() -> None:
    lines: list[str] = []

    missing = requests.get(f"{BASE_URL}/reports/00000000-0000-0000-0000-000000000000", timeout=5)
    require_status(missing, 404, "unknown report")
    lines.append("unknown report -> 404")

    key = f"normal-{uuid4()}"
    payload = {
        "title": "Verified Sales Performance Report",
        "start_date": "2026-06-01",
        "end_date": "2026-07-31",
    }
    first, elapsed = submit(payload, key)
    if elapsed >= 0.75:
        raise AssertionError(f"POST /reports took {elapsed:.3f}s instead of responding quickly")
    lines.append(f"normal submit -> 202 in {elapsed:.3f}s")

    duplicate, duplicate_elapsed = submit(payload, key)
    if duplicate["report_id"] != first["report_id"] or not duplicate.get("reused"):
        raise AssertionError("Idempotency-Key did not return the existing report job")
    lines.append(f"duplicate key -> same report in {duplicate_elapsed:.3f}s")

    report_id = str(first["report_id"])
    completed = wait_for(report_id, {"succeeded", "failed"})
    if completed["status"] != "succeeded":
        raise AssertionError(f"Normal report failed: {completed}")
    if not completed.get("download_url"):
        raise AssertionError("Succeeded report did not expose a download URL")

    download = requests.get(f"{BASE_URL}{completed['download_url']}", timeout=10)
    require_status(download, 200, "download PDF")
    if not download.content.startswith(b"%PDF"):
        raise AssertionError("Downloaded artifact is not a PDF")
    PDF_PROOF_PATH.write_bytes(download.content)
    reader = PdfReader(str(PDF_PROOF_PATH))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    if "Verified Sales Performance Report" not in extracted or "Category breakdown" not in extracted:
        raise AssertionError("Downloaded PDF is missing expected report sections")
    lines.append(f"normal report -> succeeded with {len(reader.pages)}-page PDF artifact")

    retry_payload = {
        "title": "Retry Report",
        "simulate_failures": 2,
        "max_attempts": 3,
    }
    retry_job, _ = submit(retry_payload, f"retry-{uuid4()}")
    retry_result = wait_for(str(retry_job["report_id"]), {"succeeded", "failed"}, timeout=55)
    if retry_result["status"] != "succeeded" or int(retry_result["attempts"]) != 3:
        raise AssertionError(f"Retry report did not succeed on attempt 3: {retry_result}")
    lines.append("transient failure -> retried and produced PDF on attempt 3")

    failure_payload = {
        "title": "Permanent Failure Report",
        "simulate_failures": 5,
        "max_attempts": 2,
    }
    failed_job, _ = submit(failure_payload, f"failed-{uuid4()}")
    failed_result = wait_for(str(failed_job["report_id"]), {"failed"}, timeout=40)
    if failed_result["status"] != "failed":
        raise AssertionError(f"Expected failed report: {failed_result}")

    alerts = requests.get(f"{BASE_URL}/alerts", timeout=5)
    require_status(alerts, 200, "failed report alerts")
    alert_rows = alerts.json().get("alerts", [])
    if not any(str(row.get("report_id")) == str(failed_job["report_id"]) for row in alert_rows):
        raise AssertionError("Permanent report failure did not create an alert")
    lines.append("permanent failure -> failed status and alert record")

    PROOF_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROOF_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("All PDF report background-job checks passed.")
    print(lines)
    print(f"Proof written to {PROOF_PATH}")
    print(f"PDF proof written to {PDF_PROOF_PATH}")


if __name__ == "__main__":
    main()
