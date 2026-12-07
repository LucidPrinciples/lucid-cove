-- 011_auth_sessions.sql — Multi-session auth support
-- Replaces single auth_token column on accounts with a sessions table.
-- Each sign-in link click creates a session. Multiple sessions can be active
-- simultaneously (phone + laptop + tablet). Sessions expire after 90 days.

CREATE TABLE IF NOT EXISTS auth_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    token_hash      TEXT NOT NULL,
    device_label    TEXT,                          -- e.g. "Safari iPhone", "Chrome Laptop"
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at      TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '90 days'),
    active          BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_token
    ON auth_sessions(token_hash) WHERE active = TRUE;

CREATE INDEX IF NOT EXISTS idx_auth_sessions_account
    ON auth_sessions(account_id) WHERE active = TRUE;

-- The one-time copy of accounts.auth_token into this table is gone.
-- docker/entrypoint.sh runs every file here at each app start, and the only
-- unique key on this table is the uuid primary key, so that copy added one
-- "migrated" row per account per start (last_used equal to created_at).
-- The admin account list read those rows as use. The copy is already done
-- on existing databases. init-base.sql creates this table for a new database.
-- A sign-in whose token is only on accounts still opens a session on first
-- use. Do not add a row-copying statement back to this file.

-- Cap at 10 sessions per account (cleanup old ones)
-- This is enforced in code, not here.
