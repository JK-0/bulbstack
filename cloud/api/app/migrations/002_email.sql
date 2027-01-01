ALTER TABLE users ADD COLUMN verified_at timestamptz;
-- Accounts made before email confirmation existed keep working.
UPDATE users SET verified_at = created_at;

CREATE TABLE email_tokens (
    token_hash bytea PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    purpose text NOT NULL CHECK (purpose IN ('verify', 'reset')),
    expires_at timestamptz NOT NULL
);
CREATE INDEX email_tokens_user ON email_tokens (user_id);
CREATE INDEX sessions_user ON sessions (user_id);
