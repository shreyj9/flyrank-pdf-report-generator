# FlyRank PDF Report Generator

A FastAPI, PostgreSQL, ReportLab, and Docker example that generates a sales report as a durable background job.

`POST /reports` stores a report request and immediately returns `202 Accepted`. A separate worker queries and aggregates PostgreSQL data, renders a PDF into shared artifact storage, and updates the job. Clients poll `GET /reports/{report_id}` and download the finished file through `GET /reports/{report_id}/download`.

## Architecture

```text
Client -> POST /reports -> FastAPI -> report_jobs table
                                      |
                                      v
                            background worker
                                      |
                      SQL aggregate + ReportLab
                                      |
                         shared PDF artifact volume
                                      |
Client <- status/download URL <- FastAPI
```

The job table stores status and metadata, not PDF bytes. The worker writes the PDF to artifact storage and stores only its filename in PostgreSQL.

## Features

- Fast `202 Accepted` response for slow report generation
- SQL aggregation over seeded order data
- Separate API and worker processes
- Generated two-page PDF with summary metrics, chart, grouped table, and order detail
- Shared Docker volume for PDF artifacts
- `Idempotency-Key` support to prevent duplicate reports
- Retry backoff, permanent-failure alerts, and stale-job recovery
- Download endpoint with `application/pdf`
- Unit and end-to-end verification scripts

## Run locally

Requirements: Docker Desktop and Docker Compose.

```bash
cp .env.example .env
docker compose up -d --build
```

Swagger UI: <http://localhost:8000/docs>

Run the full verification:

```bash
./scripts/verify_stack.sh
```

Stop the stack without deleting the database or report artifacts:

```bash
docker compose down
```

## API

| Method | Route | Purpose | Success |
|---|---|---|---|
| `GET` | `/health` | API and database health | `200` |
| `GET` | `/data/summary` | Preview the SQL source aggregation | `200` |
| `POST` | `/reports` | Queue a report and return immediately | `202` |
| `GET` | `/reports` | List recent report jobs | `200` |
| `GET` | `/reports/{report_id}` | Read status, attempts, errors, and download URL | `200` |
| `GET` | `/reports/{report_id}/download` | Download a completed PDF artifact | `200` |
| `GET` | `/alerts` | View permanently failed report alerts | `200` |

Example request:

```bash
curl -i -X POST http://localhost:8000/reports \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: july-sales-v1' \
  -d '{
    "title": "July Sales Performance Report",
    "start_date": "2026-07-01",
    "end_date": "2026-07-31"
  }'
```

The response includes a `report_id` and `status_url`. Poll that URL until `status` is `succeeded`; the response then includes `download_url`.

## Report pipeline

1. **Query:** The worker runs parameterized SQL for totals, averages, statuses, category revenue, daily revenue, and detailed rows.
2. **Render:** ReportLab creates a landscape PDF with reusable styles, page numbers, a category bar chart, and tables.
3. **Store:** The PDF goes to the shared `report_artifacts` Docker volume.
4. **Link:** PostgreSQL stores only `artifact_name`; the API serves it through a download endpoint.

## Reliability

- A unique `Idempotency-Key` returns the existing job instead of generating the same report twice.
- Workers claim jobs with `FOR UPDATE SKIP LOCKED`, so multiple workers can safely compete.
- Failed jobs retry with bounded exponential backoff.
- Jobs exceeding `max_attempts` become `failed` and create an alert row.
- Stale `running` jobs return to the queue if a worker disappears.

## Tests and evidence

```bash
python3 -m pytest -q
./scripts/verify_stack.sh
```

The full verification proves fast `202` acceptance, idempotency, a successful downloadable PDF, retry success on attempt three, and an alert after permanent failure. It generates:

- `docs/report-job-proof.txt`
- `docs/generated-report-proof.pdf`
- `docs/worker-log-proof.txt`

A static example is included at [`docs/sample-report.pdf`](docs/sample-report.pdf).

![Sample PDF report preview](docs/sample-report-preview.png)
