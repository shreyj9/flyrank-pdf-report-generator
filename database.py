from __future__ import annotations

import os
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://reportuser:change-me@localhost:5432/reports",
)
SCHEMA_PATH = Path(__file__).parent / "sql" / "schema.sql"


def connect() -> psycopg.Connection[Any]:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)


def wait_for_database(attempts: int = 30, delay_seconds: float = 1.0) -> None:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            with connect() as connection:
                connection.execute("SELECT 1")
            return
        except Exception as exc:  # pragma: no cover - integration behavior
            last_error = exc
            time.sleep(delay_seconds)
    raise RuntimeError("Postgres did not become ready") from last_error


def initialize_database() -> None:
    wait_for_database()
    with connect() as connection:
        connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


def database_is_healthy() -> bool:
    try:
        with connect() as connection:
            connection.execute("SELECT 1")
        return True
    except Exception:
        return False


def _convert(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date,)):
        return value.isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, list):
        return [_convert(item) for item in value]
    if isinstance(value, dict):
        return {key: _convert(item) for key, item in value.items()}
    return value


def _where_clause(start_date: str | None, end_date: str | None) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if start_date:
        clauses.append("order_date >= %s")
        params.append(start_date)
    if end_date:
        clauses.append("order_date <= %s")
        params.append(end_date)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def query_report_data(start_date: str | None, end_date: str | None) -> dict[str, Any]:
    where_sql, params = _where_clause(start_date, end_date)
    with connect() as connection:
        summary = connection.execute(
            f"""
            SELECT
                COUNT(*) AS order_count,
                COALESCE(SUM(amount), 0) AS total_revenue,
                COALESCE(AVG(amount), 0) AS average_order_value,
                COUNT(*) FILTER (WHERE status = 'completed') AS completed_count,
                COUNT(*) FILTER (WHERE status = 'processing') AS processing_count,
                COUNT(*) FILTER (WHERE status = 'refunded') AS refunded_count
            FROM orders{where_sql}
            """,
            params,
        ).fetchone()

        categories = connection.execute(
            f"""
            SELECT category, COUNT(*) AS order_count,
                   SUM(amount) AS revenue, AVG(amount) AS average_order_value
            FROM orders{where_sql}
            GROUP BY category
            ORDER BY revenue DESC, category
            """,
            params,
        ).fetchall()

        daily = connection.execute(
            f"""
            SELECT order_date, COUNT(*) AS order_count, SUM(amount) AS revenue
            FROM orders{where_sql}
            GROUP BY order_date
            ORDER BY order_date
            """,
            params,
        ).fetchall()

        orders = connection.execute(
            f"""
            SELECT id, customer_name, category, amount, order_date, status
            FROM orders{where_sql}
            ORDER BY order_date, id
            """,
            params,
        ).fetchall()

    return _convert(
        {
            "summary": summary or {},
            "categories": list(categories),
            "daily": list(daily),
            "orders": list(orders),
        }
    )

from uuid import uuid4

from psycopg.types.json import Jsonb


def _serialize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    return _convert(row) if row is not None else None


def create_or_get_report(
    *,
    title: str,
    start_date: str | None,
    end_date: str | None,
    max_attempts: int,
    simulate_failures: int,
    idempotency_key: str | None,
) -> tuple[dict[str, Any], bool]:
    report_id = uuid4()
    effective_key = (idempotency_key or "").strip() or str(report_id)
    request_payload = {
        "title": title,
        "start_date": start_date,
        "end_date": end_date,
        "simulate_failures": simulate_failures,
    }

    with connect() as connection:
        inserted = connection.execute(
            """
            INSERT INTO report_jobs (id, idempotency_key, request, max_attempts)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING *
            """,
            (report_id, effective_key, Jsonb(request_payload), max_attempts),
        ).fetchone()
        if inserted:
            return _serialize_row(inserted) or {}, False

        existing = connection.execute(
            "SELECT * FROM report_jobs WHERE idempotency_key = %s",
            (effective_key,),
        ).fetchone()
        if existing is None:
            raise RuntimeError("Idempotency lookup failed")
        return _serialize_row(existing) or {}, True


def get_report(report_id: str) -> dict[str, Any] | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT * FROM report_jobs WHERE id = %s",
            (report_id,),
        ).fetchone()
    return _serialize_row(row)


def list_reports(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM report_jobs
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [_serialize_row(row) or {} for row in rows]


def claim_next_report(worker_id: str) -> dict[str, Any] | None:
    with connect() as connection:
        with connection.transaction():
            row = connection.execute(
                """
                WITH next_report AS (
                    SELECT id
                    FROM report_jobs
                    WHERE status IN ('queued', 'retrying')
                      AND available_at <= NOW()
                    ORDER BY created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                UPDATE report_jobs AS jobs
                SET status = 'running', attempts = jobs.attempts + 1,
                    worker_id = %s, started_at = COALESCE(jobs.started_at, NOW()),
                    updated_at = NOW(), error = NULL
                FROM next_report
                WHERE jobs.id = next_report.id
                RETURNING jobs.*
                """,
                (worker_id,),
            ).fetchone()
    return _serialize_row(row)


def mark_report_succeeded(report_id: str, artifact_name: str) -> None:
    with connect() as connection:
        connection.execute(
            """
            UPDATE report_jobs
            SET status = 'succeeded', artifact_name = %s, error = NULL,
                completed_at = NOW(), updated_at = NOW()
            WHERE id = %s AND status = 'running'
            """,
            (artifact_name, report_id),
        )


def schedule_report_retry_or_fail(report: dict[str, Any], error_message: str) -> str:
    attempts = int(report["attempts"])
    max_attempts = int(report["max_attempts"])
    report_id = str(report["id"])

    if attempts < max_attempts:
        backoff_seconds = min(2**attempts, 8)
        with connect() as connection:
            connection.execute(
                """
                UPDATE report_jobs
                SET status = 'retrying', error = %s,
                    available_at = NOW() + (%s * INTERVAL '1 second'),
                    updated_at = NOW()
                WHERE id = %s
                """,
                (error_message, backoff_seconds, report_id),
            )
        return "retrying"

    with connect() as connection:
        with connection.transaction():
            connection.execute(
                """
                UPDATE report_jobs
                SET status = 'failed', error = %s,
                    completed_at = NOW(), updated_at = NOW()
                WHERE id = %s
                """,
                (error_message, report_id),
            )
            connection.execute(
                """
                INSERT INTO report_alerts (report_id, message)
                VALUES (%s, %s)
                ON CONFLICT (report_id) DO NOTHING
                """,
                (report_id, error_message),
            )
    return "failed"


def recover_stale_reports(stale_seconds: int) -> int:
    with connect() as connection:
        cursor = connection.execute(
            """
            UPDATE report_jobs
            SET status = 'retrying',
                error = 'Worker lease expired; report returned to queue',
                available_at = NOW(), updated_at = NOW(), worker_id = NULL
            WHERE status = 'running'
              AND updated_at < NOW() - (%s * INTERVAL '1 second')
            """,
            (stale_seconds,),
        )
        return cursor.rowcount


def list_report_alerts() -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT id, report_id, message, acknowledged, created_at, acknowledged_at
            FROM report_alerts
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [_serialize_row(row) or {} for row in rows]
