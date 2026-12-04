CREATE TABLE IF NOT EXISTS feedback (
    id SERIAL PRIMARY KEY,
    vacancy_id TEXT NOT NULL,
    signal TEXT NOT NULL CHECK (signal IN ('up', 'down')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);