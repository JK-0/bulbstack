-- People at the manufacturer. Separate from customers on purpose.
CREATE TABLE staff (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE,
    password_hash text,
    totp_secret text,
    totp_step bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE staff_sessions (
    token_hash bytea PRIMARY KEY,
    staff_id uuid NOT NULL REFERENCES staff ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE TABLE staff_invites (
    token_hash bytea PRIMARY KEY,
    staff_id uuid NOT NULL REFERENCES staff ON DELETE CASCADE,
    totp_secret text NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE TABLE audit (
    id bigserial PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    who text NOT NULL,
    action text NOT NULL,
    detail text NOT NULL
);
CREATE TABLE batches (
    id bigserial PRIMARY KEY,
    model text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL
);

-- made: identity created. ready: tested, customers may add it. blocked: stolen or hacked.
ALTER TABLE devices
    ADD COLUMN status text NOT NULL DEFAULT 'made' CHECK (status IN ('made', 'ready', 'blocked')),
    ADD COLUMN batch_id bigint REFERENCES batches,
    ADD COLUMN certificate text,
    ADD COLUMN first_seen_at timestamptz;
-- Bulbs registered before the factory app existed are already with customers.
UPDATE devices SET status = 'ready';
CREATE INDEX devices_batch ON devices (batch_id);
