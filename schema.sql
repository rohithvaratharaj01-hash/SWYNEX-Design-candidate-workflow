-- Candidate workflow schema (SQLite). SYNTHETIC practice design - SWYNEX Task 1.
-- Reference tables (actor_role, workflow_state, transition, transition_permission) are
-- seeded from schema/workflow.json by src/build_db.py, so the JSON stays the single source
-- of truth. Rules are enforced by CHECK constraints and triggers (default DENY).
PRAGMA foreign_keys = ON;

-- 1. Who can act --------------------------------------------------------------
CREATE TABLE actor_role (
    role        TEXT PRIMARY KEY,
    side        TEXT NOT NULL CHECK (side IN ('candidate', 'employer', 'read_only')),
    description TEXT NOT NULL
);

-- 2. Where an application can be ----------------------------------------------
CREATE TABLE workflow_state (
    state           TEXT PRIMARY KEY,
    coarse_status   TEXT NOT NULL CHECK (coarse_status IN ('open', 'pending', 'closed')),
    is_terminal     INTEGER NOT NULL CHECK (is_terminal IN (0, 1)),
    holder          TEXT NOT NULL CHECK (holder IN ('candidate', 'recruiter', 'joint', 'none')),
    recruiter_label TEXT NOT NULL,   -- what recruiters see
    candidate_label TEXT NOT NULL,   -- what the candidate sees
    CHECK (is_terminal = (coarse_status = 'closed'))
);

-- 3. Which moves exist --------------------------------------------------------
CREATE TABLE transition (
    transition_id TEXT PRIMARY KEY,
    action        TEXT NOT NULL,
    from_state    TEXT NOT NULL REFERENCES workflow_state (state),
    to_state      TEXT NOT NULL REFERENCES workflow_state (state),
    UNIQUE (from_state, to_state),
    CHECK (from_state <> to_state)
);

CREATE TRIGGER trg_transition_not_from_terminal
BEFORE INSERT ON transition
WHEN (SELECT is_terminal FROM workflow_state WHERE state = NEW.from_state) = 1
BEGIN
    SELECT RAISE(ABORT, 'terminal state cannot have outgoing transitions');
END;

-- 4. Who may make which move --------------------------------------------------
CREATE TABLE transition_permission (
    transition_id TEXT NOT NULL REFERENCES transition (transition_id),
    role          TEXT NOT NULL REFERENCES actor_role (role),
    PRIMARY KEY (transition_id, role)
);

CREATE TRIGGER trg_no_read_only_permission
BEFORE INSERT ON transition_permission
WHEN (SELECT side FROM actor_role WHERE role = NEW.role) = 'read_only'
BEGIN
    SELECT RAISE(ABORT, 'read_only role cannot hold transition permissions');
END;

-- 5. The application record (fields from practice-data.csv + resolved state) ----
CREATE TABLE application (
    application_id     TEXT PRIMARY KEY
                       CHECK (application_id GLOB 'APPLICATION-[0-9][0-9][0-9][0-9]'),
    role               TEXT NOT NULL REFERENCES actor_role (role)
                       CHECK (role IN ('owner', 'agent', 'requester')),
    status             TEXT NOT NULL CHECK (status IN ('open', 'pending', 'closed')),
    workflow_state     TEXT REFERENCES workflow_state (state),  -- NULL = not yet resolved (legacy import)
    submitted_date_raw TEXT,                                    -- original value, never overwritten
    submitted_date_iso TEXT
                       CHECK (submitted_date_iso IS NULL
                              OR submitted_date_iso GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'),
    reviewer_role      TEXT NOT NULL REFERENCES actor_role (role)
                       CHECK (reviewer_role IN ('recruiter', 'viewer')),
    CHECK (workflow_state = 'DRAFT' OR submitted_date_raw IS NOT NULL)  -- date required once submitted
);

CREATE TRIGGER trg_application_status_matches_state_ins
BEFORE INSERT ON application
WHEN NEW.workflow_state IS NOT NULL
 AND (SELECT coarse_status FROM workflow_state WHERE state = NEW.workflow_state) <> NEW.status
BEGIN
    SELECT RAISE(ABORT, 'status does not match workflow_state');
END;

CREATE TRIGGER trg_application_status_matches_state_upd
BEFORE UPDATE ON application
WHEN NEW.workflow_state IS NOT NULL
 AND (SELECT coarse_status FROM workflow_state WHERE state = NEW.workflow_state) <> NEW.status
BEGIN
    SELECT RAISE(ABORT, 'status does not match workflow_state');
END;

-- 6. Audit trail: every state change is an INSERT here, validated by trigger ------
CREATE TABLE application_history (
    history_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL REFERENCES application (application_id),
    from_state     TEXT NOT NULL REFERENCES workflow_state (state),
    to_state       TEXT NOT NULL REFERENCES workflow_state (state),
    actor_role     TEXT NOT NULL REFERENCES actor_role (role),
    note           TEXT,
    changed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TRIGGER trg_history_validate
BEFORE INSERT ON application_history
BEGIN
    SELECT RAISE(ABORT, 'from_state does not match the application current state')
    WHERE (SELECT workflow_state FROM application
           WHERE application_id = NEW.application_id) IS NOT NEW.from_state;

    SELECT RAISE(ABORT, 'transition not permitted for this role')
    WHERE NOT EXISTS (
        SELECT 1
        FROM transition t
        JOIN transition_permission p ON p.transition_id = t.transition_id
        WHERE t.from_state = NEW.from_state
          AND t.to_state   = NEW.to_state
          AND p.role       = NEW.actor_role
    );
END;

CREATE TRIGGER trg_history_apply
AFTER INSERT ON application_history
BEGIN
    UPDATE application
       SET workflow_state = NEW.to_state,
           status = (SELECT coarse_status FROM workflow_state WHERE state = NEW.to_state)
     WHERE application_id = NEW.application_id;
END;
