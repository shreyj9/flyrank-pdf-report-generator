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
