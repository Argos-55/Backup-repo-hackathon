-- Idempotent migration: paired baseline columns on existing databases.
-- Safe to re-run. Fresh installs get these columns from 01-schema.sql.

ALTER TABLE results
    ADD COLUMN IF NOT EXISTS prompt_condition TEXT NOT NULL DEFAULT 'slang';

ALTER TABLE results
    ADD COLUMN IF NOT EXISTS pair_group_id TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'results_prompt_condition_check'
    ) THEN
        ALTER TABLE results
            ADD CONSTRAINT results_prompt_condition_check
            CHECK (prompt_condition IN ('slang', 'control'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_results_prompt_condition ON results(prompt_condition);
CREATE INDEX IF NOT EXISTS idx_results_pair_group_id ON results(pair_group_id);
