CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer_name TEXT NOT NULL,
    category TEXT NOT NULL,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    order_date DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'processing', 'refunded'))
);

INSERT INTO orders (id, customer_name, category, amount, order_date, status) VALUES
    (1, 'Acme Labs', 'SEO', 1499.00, '2026-06-03', 'completed'),
    (2, 'Northstar Media', 'Content', 875.50, '2026-06-05', 'completed'),
    (3, 'BluePeak Retail', 'Analytics', 2200.00, '2026-06-07', 'completed'),
    (4, 'Cedar Health', 'SEO', 990.00, '2026-06-10', 'processing'),
    (5, 'Orbit Foods', 'Content', 640.00, '2026-06-12', 'completed'),
    (6, 'Harbor Finance', 'Analytics', 1850.00, '2026-06-14', 'completed'),
    (7, 'Juniper Travel', 'SEO', 1225.00, '2026-06-18', 'refunded'),
    (8, 'Summit Legal', 'Content', 760.00, '2026-06-21', 'completed'),
    (9, 'Maple Works', 'Analytics', 2100.00, '2026-06-24', 'completed'),
    (10, 'Nova Education', 'SEO', 1350.00, '2026-06-28', 'completed'),
    (11, 'Acme Labs', 'Analytics', 1750.00, '2026-07-02', 'completed'),
    (12, 'Northstar Media', 'SEO', 1120.00, '2026-07-04', 'completed'),
    (13, 'BluePeak Retail', 'Content', 930.00, '2026-07-07', 'processing'),
    (14, 'Cedar Health', 'Analytics', 2400.00, '2026-07-10', 'completed'),
    (15, 'Orbit Foods', 'SEO', 810.00, '2026-07-13', 'completed'),
    (16, 'Harbor Finance', 'Content', 1250.00, '2026-07-16', 'completed'),
    (17, 'Juniper Travel', 'Analytics', 1950.00, '2026-07-19', 'completed'),
    (18, 'Summit Legal', 'SEO', 1050.00, '2026-07-22', 'processing'),
    (19, 'Maple Works', 'Content', 720.00, '2026-07-25', 'completed'),
    (20, 'Nova Education', 'Analytics', 2600.00, '2026-07-28', 'completed')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS report_jobs (
    id UUID PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    request JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'retrying', 'succeeded', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts BETWEEN 1 AND 5),
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    worker_id TEXT,
    artifact_name TEXT,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS report_jobs_queue_idx
ON report_jobs (status, available_at, created_at);

CREATE TABLE IF NOT EXISTS report_alerts (
    id BIGSERIAL PRIMARY KEY,
    report_id UUID NOT NULL UNIQUE REFERENCES report_jobs(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);
