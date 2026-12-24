-- Cached input tokens on usage rows. IF NOT EXISTS keeps a re-run as a no-op.

ALTER TABLE jw_metrics ADD COLUMN IF NOT EXISTS tokens_cached INTEGER;
