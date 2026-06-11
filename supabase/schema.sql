-- Jobs table
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,                        -- SHA256 hash
    title TEXT NOT NULL,
    organisation TEXT NOT NULL,
    category TEXT NOT NULL,                     -- banking/railway/civil_services/state_psc/defence
    qualification TEXT NOT NULL,                -- graduate/12th/10th/postgraduate
    age_min INTEGER,
    age_max INTEGER,
    reservations TEXT[],                        -- {"SC","ST","OBC","General","EWS"}
    total_vacancies INTEGER,
    application_start DATE,
    application_deadline DATE NOT NULL,
    official_link TEXT,
    scraped_at TIMESTAMPTZ DEFAULT NOW(),
    notification_sent BOOLEAN DEFAULT FALSE,
    search_vector TSVECTOR                      -- for full-text search
);

-- Users table (Telegram subscribers)
CREATE TABLE users (
    telegram_id BIGINT PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    subscribed_at TIMESTAMPTZ DEFAULT NOW(),
    is_active BOOLEAN DEFAULT TRUE,
    filter_categories TEXT[],
    filter_qualifications TEXT[],
    filter_age_max INTEGER,
    filter_reservations TEXT[],
    notify_email TEXT,
    last_request_at TIMESTAMPTZ DEFAULT NULL    -- timestamp tracking user search queries for rate-limiting cooldowns
);

-- Notifications log
CREATE TABLE notifications (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT REFERENCES users(telegram_id),
    job_id TEXT REFERENCES jobs(id),
    sent_at TIMESTAMPTZ DEFAULT NOW(),
    notification_type TEXT                     -- 'new_job' | 'deadline_reminder' | 'digest'
);

-- Scrape run audit log
CREATE TABLE scrape_runs (
    id BIGSERIAL PRIMARY KEY,
    portal TEXT NOT NULL,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    count_new INTEGER DEFAULT 0,
    count_duplicate INTEGER DEFAULT 0,
    count_errors INTEGER DEFAULT 0,
    error_details JSONB
);

-- Indexes
CREATE INDEX idx_jobs_deadline ON jobs(application_deadline);
CREATE INDEX idx_jobs_category ON jobs(category);
CREATE INDEX idx_jobs_notification_sent ON jobs(notification_sent);
CREATE INDEX idx_jobs_search ON jobs USING GIN(search_vector);
CREATE INDEX idx_notifications_telegram ON notifications(telegram_id);
CREATE INDEX idx_users_last_request ON users(last_request_at);

-- Migrations/Alter statements for existing setups
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_request_at TIMESTAMPTZ DEFAULT NULL;
CREATE INDEX IF NOT EXISTS idx_users_last_request ON users(last_request_at);

-- Full-Text Search Trigger Function
CREATE OR REPLACE FUNCTION update_search_vector()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_vector := to_tsvector('english', 
        COALESCE(NEW.title, '') || ' ' || 
        COALESCE(NEW.organisation, '') || ' ' || 
        COALESCE(NEW.category, '')
    );
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER jobs_search_vector_update
    BEFORE INSERT OR UPDATE ON jobs
    FOR EACH ROW EXECUTE FUNCTION update_search_vector();

-- Full-Text Search RPC Function
CREATE OR REPLACE FUNCTION search_jobs(query TEXT)
RETURNS SETOF jobs AS $$
BEGIN
    RETURN QUERY
    SELECT * FROM jobs
    WHERE search_vector @@ plainto_tsquery('english', query)
    ORDER BY ts_rank(search_vector, plainto_tsquery('english', query)) DESC
    LIMIT 20;
END;
$$ LANGUAGE plpgsql;

-- Row Level Security
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_runs ENABLE ROW LEVEL SECURITY;

-- Service role has full access (used by the bot backend)
CREATE POLICY "service_role_full_access_jobs" ON jobs
    FOR ALL USING (auth.role() = 'service_role');

CREATE POLICY "service_role_full_access_users" ON users
    FOR ALL USING (auth.role() = 'service_role');

CREATE POLICY "service_role_full_access_notifications" ON notifications
    FOR ALL USING (auth.role() = 'service_role');

CREATE POLICY "service_role_full_access_scrape_runs" ON scrape_runs
    FOR ALL USING (auth.role() = 'service_role');

-- Views
-- Jobs closing in next 7 days
CREATE OR REPLACE VIEW upcoming_deadlines AS
SELECT * FROM jobs
WHERE application_deadline BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days'
  AND notification_sent = TRUE
ORDER BY application_deadline ASC;

-- Portal scrape health summary
CREATE OR REPLACE VIEW scrape_health AS
SELECT 
    portal,
    MAX(completed_at) AS last_successful_run,
    SUM(count_new) AS total_new_jobs,
    SUM(count_errors) AS total_errors
FROM scrape_runs
GROUP BY portal;
