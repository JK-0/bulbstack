CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash bytea PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id text PRIMARY KEY,
    claim_hash bytea NOT NULL,
    owner uuid REFERENCES users ON DELETE SET NULL,
    name text NOT NULL DEFAULT 'Bulb',
    state jsonb,
    online boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS devices_owner ON devices (owner);
CREATE TABLE IF NOT EXISTS attempts (
    key text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS attempts_key ON attempts (key, at);
