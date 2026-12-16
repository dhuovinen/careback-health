-- In-app feedback (PLT-10, ADR-064): what a member wrote and which screen they were on. It is kept outside the
-- household records (no row-level security), goes with the member when they or their household are deleted, and is
-- in the household's export. The owner reads it on the admin screen or with `mhs-admin feedback list`.
CREATE TABLE app.feedback (
    id bigserial PRIMARY KEY,
    household_id uuid NOT NULL REFERENCES app.households (id) ON DELETE CASCADE,
    member_id uuid NOT NULL REFERENCES app.members (id) ON DELETE CASCADE,
    category text NOT NULL,              -- problem, idea, confusing, praise
    message text NOT NULL,
    contact_ok boolean NOT NULL DEFAULT false,
    page_path text NOT NULL DEFAULT '',  -- the path the member came from, without its query string
    screen text NOT NULL DEFAULT '',     -- that path's route, such as the visit page's
    viewport text NOT NULL DEFAULT '',   -- e.g. 1280x720, filled in by app.js
    user_agent text NOT NULL DEFAULT '',
    app_version text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'new',  -- new, done
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX feedback_created ON app.feedback (created_at);
CREATE INDEX feedback_member ON app.feedback (member_id, created_at);
GRANT SELECT, INSERT, UPDATE, DELETE ON app.feedback TO {app};
GRANT USAGE ON SEQUENCE app.feedback_id_seq TO {app};
