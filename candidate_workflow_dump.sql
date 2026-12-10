BEGIN TRANSACTION;
CREATE TABLE actor_role (
    role        TEXT PRIMARY KEY,
    side        TEXT NOT NULL CHECK (side IN ('candidate', 'employer', 'read_only')),
    description TEXT NOT NULL
);
INSERT INTO "actor_role" VALUES('owner','candidate','Candidate who owns the application');
INSERT INTO "actor_role" VALUES('agent','candidate','Authorised representative acting on behalf of the owner');
INSERT INTO "actor_role" VALUES('requester','employer','Hiring manager who raised the job requisition');
INSERT INTO "actor_role" VALUES('recruiter','employer','Recruiter who reviews and moves applications');
INSERT INTO "actor_role" VALUES('viewer','read_only','Read-only reviewer; holds no transition permissions');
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
INSERT INTO "application" VALUES('APPLICATION-0001','owner','pending',NULL,'Submitted Date 1',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0002','agent','pending',NULL,'Submitted Date 2',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0003','owner','pending',NULL,'Submitted Date 3',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0004','requester','closed',NULL,'Submitted Date 4',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0005','agent','closed',NULL,'Submitted Date 5',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0006','requester','pending',NULL,'Submitted Date 1',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0007','owner','closed',NULL,'Submitted Date 2',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0008','agent','pending',NULL,'Submitted Date 3',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0009','agent','pending',NULL,'Submitted Date 4',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0010','requester','closed',NULL,'Submitted Date 5',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0011','agent','open','SUBMITTED','Submitted Date 1',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0012','owner','closed',NULL,'Submitted Date 2',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0013','owner','pending',NULL,'Submitted Date 3',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0014','requester','pending',NULL,'Submitted Date 4',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0015','owner','open','SUBMITTED','Submitted Date 5',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0016','owner','open','SUBMITTED','Submitted Date 1',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0017','owner','open','SUBMITTED','Submitted Date 2',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0018','requester','open','SUBMITTED','Submitted Date 3',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0019','agent','pending',NULL,'Submitted Date 4',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0020','requester','open','SUBMITTED','Submitted Date 5',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0021','agent','pending',NULL,'Submitted Date 1',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0022','owner','open','SUBMITTED','Submitted Date 2',NULL,'recruiter');
INSERT INTO "application" VALUES('APPLICATION-0023','agent','open','SUBMITTED','Submitted Date 3',NULL,'viewer');
INSERT INTO "application" VALUES('APPLICATION-0024','owner','open','SUBMITTED','Submitted Date 4',NULL,'viewer');
CREATE TABLE application_history (
    history_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL REFERENCES application (application_id),
    from_state     TEXT NOT NULL REFERENCES workflow_state (state),
    to_state       TEXT NOT NULL REFERENCES workflow_state (state),
    actor_role     TEXT NOT NULL REFERENCES actor_role (role),
    note           TEXT,
    changed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE transition (
    transition_id TEXT PRIMARY KEY,
    action        TEXT NOT NULL,
    from_state    TEXT NOT NULL REFERENCES workflow_state (state),
    to_state      TEXT NOT NULL REFERENCES workflow_state (state),
    UNIQUE (from_state, to_state),
    CHECK (from_state <> to_state)
);
INSERT INTO "transition" VALUES('TR01','submit','DRAFT','SUBMITTED');
INSERT INTO "transition" VALUES('TR02','start_screening','SUBMITTED','SCREENING');
INSERT INTO "transition" VALUES('TR03','shortlist','SCREENING','SHORTLISTED');
INSERT INTO "transition" VALUES('TR04','schedule_interview','SHORTLISTED','INTERVIEW');
INSERT INTO "transition" VALUES('TR05','extend_offer','INTERVIEW','OFFER');
INSERT INTO "transition" VALUES('TR06','accept_offer','OFFER','HIRED');
INSERT INTO "transition" VALUES('TR07','reject','SUBMITTED','REJECTED');
INSERT INTO "transition" VALUES('TR08','reject','SCREENING','REJECTED');
INSERT INTO "transition" VALUES('TR09','reject','SHORTLISTED','REJECTED');
INSERT INTO "transition" VALUES('TR10','reject','INTERVIEW','REJECTED');
INSERT INTO "transition" VALUES('TR11','rescind_offer','OFFER','REJECTED');
INSERT INTO "transition" VALUES('TR12','withdraw','DRAFT','WITHDRAWN');
INSERT INTO "transition" VALUES('TR13','withdraw','SUBMITTED','WITHDRAWN');
INSERT INTO "transition" VALUES('TR14','withdraw','SCREENING','WITHDRAWN');
INSERT INTO "transition" VALUES('TR15','withdraw','SHORTLISTED','WITHDRAWN');
INSERT INTO "transition" VALUES('TR16','withdraw','INTERVIEW','WITHDRAWN');
INSERT INTO "transition" VALUES('TR17','decline_offer','OFFER','WITHDRAWN');
CREATE TABLE transition_permission (
    transition_id TEXT NOT NULL REFERENCES transition (transition_id),
    role          TEXT NOT NULL REFERENCES actor_role (role),
    PRIMARY KEY (transition_id, role)
);
INSERT INTO "transition_permission" VALUES('TR01','owner');
INSERT INTO "transition_permission" VALUES('TR01','agent');
INSERT INTO "transition_permission" VALUES('TR02','recruiter');
INSERT INTO "transition_permission" VALUES('TR03','recruiter');
INSERT INTO "transition_permission" VALUES('TR04','recruiter');
INSERT INTO "transition_permission" VALUES('TR05','recruiter');
INSERT INTO "transition_permission" VALUES('TR05','requester');
INSERT INTO "transition_permission" VALUES('TR06','owner');
INSERT INTO "transition_permission" VALUES('TR07','recruiter');
INSERT INTO "transition_permission" VALUES('TR08','recruiter');
INSERT INTO "transition_permission" VALUES('TR09','recruiter');
INSERT INTO "transition_permission" VALUES('TR09','requester');
INSERT INTO "transition_permission" VALUES('TR10','recruiter');
INSERT INTO "transition_permission" VALUES('TR10','requester');
INSERT INTO "transition_permission" VALUES('TR11','recruiter');
INSERT INTO "transition_permission" VALUES('TR11','requester');
INSERT INTO "transition_permission" VALUES('TR12','owner');
INSERT INTO "transition_permission" VALUES('TR12','agent');
INSERT INTO "transition_permission" VALUES('TR13','owner');
INSERT INTO "transition_permission" VALUES('TR13','agent');
INSERT INTO "transition_permission" VALUES('TR14','owner');
INSERT INTO "transition_permission" VALUES('TR14','agent');
INSERT INTO "transition_permission" VALUES('TR15','owner');
INSERT INTO "transition_permission" VALUES('TR15','agent');
INSERT INTO "transition_permission" VALUES('TR16','owner');
INSERT INTO "transition_permission" VALUES('TR16','agent');
INSERT INTO "transition_permission" VALUES('TR17','owner');
CREATE TABLE workflow_state (
    state           TEXT PRIMARY KEY,
    coarse_status   TEXT NOT NULL CHECK (coarse_status IN ('open', 'pending', 'closed')),
    is_terminal     INTEGER NOT NULL CHECK (is_terminal IN (0, 1)),
    holder          TEXT NOT NULL CHECK (holder IN ('candidate', 'recruiter', 'joint', 'none')),
    recruiter_label TEXT NOT NULL,   -- what recruiters see
    candidate_label TEXT NOT NULL,   -- what the candidate sees
    CHECK (is_terminal = (coarse_status = 'closed'))
);
INSERT INTO "workflow_state" VALUES('DRAFT','open',0,'candidate','(not visible to recruiters)','Draft');
INSERT INTO "workflow_state" VALUES('SUBMITTED','open',0,'recruiter','New application','Submitted');
INSERT INTO "workflow_state" VALUES('SCREENING','pending',0,'recruiter','Screening','In review');
INSERT INTO "workflow_state" VALUES('SHORTLISTED','pending',0,'recruiter','Shortlisted','In review');
INSERT INTO "workflow_state" VALUES('INTERVIEW','pending',0,'joint','Interview stage','Interview');
INSERT INTO "workflow_state" VALUES('OFFER','pending',0,'candidate','Offer extended','Offer received');
INSERT INTO "workflow_state" VALUES('HIRED','closed',1,'none','Hired','Hired');
INSERT INTO "workflow_state" VALUES('REJECTED','closed',1,'none','Rejected','Not selected');
INSERT INTO "workflow_state" VALUES('WITHDRAWN','closed',1,'none','Withdrawn / offer declined','Withdrawn');
CREATE TRIGGER trg_transition_not_from_terminal
BEFORE INSERT ON transition
WHEN (SELECT is_terminal FROM workflow_state WHERE state = NEW.from_state) = 1
BEGIN
    SELECT RAISE(ABORT, 'terminal state cannot have outgoing transitions');
END;
CREATE TRIGGER trg_no_read_only_permission
BEFORE INSERT ON transition_permission
WHEN (SELECT side FROM actor_role WHERE role = NEW.role) = 'read_only'
BEGIN
    SELECT RAISE(ABORT, 'read_only role cannot hold transition permissions');
END;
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
DELETE FROM "sqlite_sequence";
COMMIT;
