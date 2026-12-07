-- Newest session use and newest event per account, for the accounts list read.
-- Plain CREATE INDEX. IF NOT EXISTS keeps a re-run as a no-op.

CREATE INDEX IF NOT EXISTS idx_te_presence_timestamp
    ON tuning_events (presence_id, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_account_used
    ON auth_sessions (account_id, last_used DESC);
