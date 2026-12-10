# Task 1: Design candidate workflow

**SWYNEX Full Stack Developer Internship, Task 1 (simulated recruitment portal)**
Author: Saravanan S, Intern ID SWX-2026-005200
All data in this repository is **synthetic practice data**. No credentials, real candidate records or personal contact details are included.

## 1. What this delivers

| Required item (brief / checklist) | Where |
|---|---|
| Workflow: candidate and recruiter states with transition permissions | [`docs/workflow.md`](docs/workflow.md), [`docs/workflow-diagram.png`](docs/workflow-diagram.png), [`schema/workflow.json`](schema/workflow.json) |
| Schema | [`schema/schema.sql`](schema/schema.sql) (SQLite, with triggers), [`schema/application.schema.json`](schema/application.schema.json) (input record) |
| Original-to-output workflow | Section 6 below, [`output/workflow-output.csv`](output/workflow-output.csv), [`output/CHANGES.md`](output/CHANGES.md) |
| At least 3 validation cases (expected, observed, evidence) | Section 8 below (13 cases), [`output/validation-results.csv`](output/validation-results.csv), [`output/validation-log.txt`](output/validation-log.txt) |
| Inputs, assumptions, setup, limitations | Sections 3, 4, 7, 9 |

## 2. Workflow in one picture

![Candidate workflow](docs/workflow-diagram.png)

**Nine states**, five actor roles, 17 transitions, default deny. Each state has a recruiter-facing label and a candidate-facing label, and rolls up into the coarse `status` used in the practice data.

| Coarse `status` | States |
|---|---|
| `open` | DRAFT, SUBMITTED |
| `pending` | SCREENING, SHORTLISTED, INTERVIEW, OFFER |
| `closed` | HIRED, REJECTED, WITHDRAWN (terminal) |

Who may do what (full table in [`docs/workflow.md`](docs/workflow.md)):

| Actor | Side | Permitted moves |
|---|---|---|
| owner | candidate | submit, withdraw (any pre-offer state), accept offer, decline offer |
| agent | candidate | submit and withdraw on the owner's behalf; **cannot** accept or decline an offer |
| recruiter | employer | start screening, shortlist, schedule interview, extend offer, reject, rescind offer |
| requester (hiring manager) | employer | extend offer, reject (after shortlist), rescind offer |
| viewer | read-only | none |

## 3. Inputs

| File | Description |
|---|---|
| `input/practice-data.csv` | 24 records, 5 fields: `application_id`, `role`, `status`, `submitted_date`, `reviewer_role` (supplied by the task) |
| `input/data-dictionary.csv` | Field definitions (supplied) |
| `input/mock-input.json` | Same 24 records as JSON (verified identical to the CSV, test T10) |
| `input/validation-template.csv` | Template for the test log (supplied) |
| `tests/data/*.csv` | **Synthetic** files I created for tests: `empty.csv`, `missing-value.csv`, `violation.csv` |

Originals are never modified; their SHA-256 values are in `input/CHECKSUMS.sha256` and re-checked after every run (T10).

Data profile of `practice-data.csv`: role owner 10 / agent 8 / requester 6; status open 9 / pending 10 / closed 5; reviewer_role recruiter 15 / viewer 9; `submitted_date` holds five repeating placeholders ("Submitted Date 1" to "Submitted Date 5").

## 4. Assumptions and decisions

| # | Assumption / decision |
|---|---|
| A1 | The data dictionary only calls `role` a "fictional practice value". I interpret `owner` = candidate who owns the application, `agent` = representative acting for the owner, `requester` = hiring manager who raised the requisition. |
| A2 | `reviewer_role` is the permission level of the reviewer assigned to the record: `recruiter` can move applications, `viewer` is read-only. |
| A3 | `status` (open / pending / closed) is a **coarse** phase. The design adds finer states and maps each back to a coarse status. |
| A4 | The practice file has no stage column. Resolution rule: `open` maps to SUBMITTED (exact); `pending` maps to the entry stage SCREENING and is labelled `assumed_entry_stage`; `closed` stays **blank** because the outcome (hired / rejected / withdrawn) is not recorded, and is flagged `CLOSED_OUTCOME_UNSPECIFIED`. |
| A5 | `submitted_date` should be ISO 8601 per the data dictionary, but all 24 values are placeholders. They are **kept unchanged**, raise warning `W_DATE_NOT_ISO`, and `submitted_date_iso` stays blank. Nothing is invented. |
| A6 | DRAFT exists in the design (pre-submission, candidate side) but not in the data, because every practice record already has a submitted date. |
| A7 | Design choice: an agent may submit or withdraw for the owner but may not accept or decline an offer, because that commits the candidate. |
| A8 | Declining an offer is recorded as WITHDRAWN; rescinding an offer is recorded as REJECTED. A reason code can be added later. |
| A9 | Errors (missing field, bad value, bad id, duplicate id) make a record INVALID. The placeholder date is only a warning, otherwise all 24 supplied records would be rejected. |

## 5. Schema

* `schema/workflow.json` is the **single source of truth** (states, transitions, permissions).
* `schema/schema.sql` has reference tables (`actor_role`, `workflow_state`, `transition`, `transition_permission`), the `application` table with CHECK constraints for every enumerated field and the id pattern, and an audit table `application_history`.
* Every state change is an INSERT into `application_history`. A trigger blocks it unless `from_state` equals the application's current state **and** a permission row exists for that role. A second trigger then updates `workflow_state` and `status`.
* `application.workflow_state` is NULL when the stage is not known (assumed or unspecified), so the database never stores an invented fact.

## 6. Original-to-output workflow

```mermaid
flowchart LR
    A["input/practice-data.csv (24 rows, unchanged)"] --> B["Read as text, no type coercion"]
    B --> C["Validate each record against documented constraints"]
    C --> D["Resolve workflow state (rule A4)"]
    D --> E["Look up permitted actions for role and reviewer_role"]
    E --> F["Add flags and labels"]
    F --> G["output/workflow-output.csv and .json"]
    G --> H["src/build_db.py loads valid rows into SQLite"]
```

Field mapping (the first five output columns are the original fields, untouched):

| Output column | Source / rule |
|---|---|
| `application_id`, `role`, `status`, `submitted_date`, `reviewer_role` | copied from input exactly as supplied |
| `validation_result`, `errors`, `warnings` | constraint checks (VALID / INVALID, `E_*` codes, `W_DATE_NOT_ISO`) |
| `submitted_date_iso` | the date only if it is real ISO 8601, otherwise blank |
| `workflow_state`, `state_resolution` | rule A4 (`exact`, `assumed_entry_stage`, `terminal_outcome_unspecified`, or `provided`) |
| `recruiter_label`, `candidate_label` | state labels from `workflow.json` |
| `role_actions`, `reviewer_actions` | actions the record's `role` and `reviewer_role` may take in that state |
| `flags` | `NO_RECRUITER_ASSIGNED` (open or pending record whose reviewer is a viewer), `CLOSED_OUTCOME_UNSPECIFIED` |

Result on the practice data: 24 in, 24 out, 24 VALID, 0 INVALID, 24 date warnings; 9 records resolved to SUBMITTED, 10 to assumed SCREENING, 5 closed with outcome unspecified; **7 active records have only a read-only reviewer and cannot advance until a recruiter is assigned.**

## 7. How to reproduce

Requirements: Python 3.9 or newer (tested on 3.12). No third-party packages. Graphviz `dot` is optional and only needed to redraw the diagram.

```bash
python src/run_validation.py                              # runs the practice data + all 13 tests, writes output/ and the table below
python src/run_pipeline.py run --input input/practice-data.csv --out-dir output
python src/run_pipeline.py check --role agent --from OFFER --to HIRED   # prints DENIED ... ROLE_NOT_PERMITTED
python src/build_db.py --load output/workflow-output.csv  # SQLite dump -> output/candidate_workflow_dump.sql
python src/build_docs.py                                  # regenerates docs/ from schema/workflow.json
```

## 8. Validation evidence

Expected values were written before the run; observed values are produced by the run; PASS is set by code, not by hand. To confirm the tests can fail, I temporarily let the agent accept offers in `workflow.json`: T06 and T11 turned FAIL, and I then restored the file.

<!-- VALIDATION:START -->
| ID | Test case | Expected | Observed | Result |
|---|---|---|---|---|
| T01 | Normal input | Exit 0; 24 records in, 24 out; all 24 VALID; original 5 columns unchanged; 24 placeholder-date warnings (value kept, not replaced) | exit 0; 24 in, 24 out; VALID=24 INVALID=0; original columns identical=True; W_DATE_NOT_ISO=24 | **PASS** |
| T02 | Missing or empty input | Header-only file is rejected: exit 2, message INPUT_EMPTY, no output files written | exit 2; INPUT_EMPTY in message=True; output files written=False | **PASS** |
| T03 | Constraint violation | 6 synthetic rows: 1 VALID; 5 INVALID with E_BAD_ROLE, E_BAD_STATUS, E_BAD_REVIEWER_ROLE, E_BAD_ID_FORMAT, E_DUPLICATE_ID (one each); invalid rows get no workflow state | errors per row = ['', 'E_BAD_ROLE', 'E_BAD_STATUS', 'E_BAD_REVIEWER_ROLE', 'E_BAD_ID_FORMAT', 'E_DUPLICATE_ID'] | **PASS** |
| T04 | Missing value in a record | Blank status and blank reviewer_role are flagged E_MISSING_FIELD; blanks stay blank in the output (no silent replacement); the complete row stays VALID | row errors = ['', 'E_MISSING_FIELD:status', 'E_MISSING_FIELD:reviewer_role']; status of row 2 = ''; reviewer_role of row 3 = '' | **PASS** |
| T05 | Permission allowed | Recruiter may move SCREENING -> SHORTLISTED: exit 0, ALLOWED | ALLOWED role=recruiter SCREENING->SHORTLISTED reason=ALLOWED (exit 0) | **PASS** |
| T06 | Permission denied: agent cannot accept offer | Agent may not accept an offer (owner only): exit 1, DENIED ROLE_NOT_PERMITTED | DENIED role=agent OFFER->HIRED reason=ROLE_NOT_PERMITTED (exit 1) | **PASS** |
| T07 | Viewer is read-only | Viewer move is denied: exit 1, DENIED READ_ONLY_ROLE | DENIED role=viewer SUBMITTED->SCREENING reason=READ_ONLY_ROLE (exit 1); viewer allowed in 0 of 81 state pairs | **PASS** |
| T08 | Illegal skip of stages | Skipping stages is denied even for a recruiter: exit 1, DENIED NO_SUCH_TRANSITION | DENIED role=recruiter SUBMITTED->OFFER reason=NO_SUCH_TRANSITION (exit 1) | **PASS** |
| T09 | Terminal state has no exits | Leaving a terminal state is denied: exit 1, DENIED TERMINAL_STATE | DENIED role=recruiter HIRED->SCREENING reason=TERMINAL_STATE (exit 1); allowed moves out of terminal states (all roles) = 0 | **PASS** |
| T10 | Original inputs unmodified; JSON input equals CSV input | SHA-256 of every file in input/ equals the checksum recorded before any run; mock-input.json produces byte-identical output to practice-data.csv | changed input files = none; JSON output identical to CSV output = True | **PASS** |
| T11 | SQL schema enforces permissions and constraints | Triggers/CHECKs block: agent accept, viewer accept, wrong from_state, exit from terminal, bad id, bad role, status/state mismatch. Owner accept succeeds and sets workflow_state=HIRED, status=closed | blocked=7 of 7 bad operations; owner accept accepted=True; final state/status=('HIRED', 'closed') | **PASS** |
| T12 | Exhaustive matrix: engine = SQL = workflow.json | For all 5 roles x 9 x 9 state pairs (405), the Python engine and the SQL triggers allow exactly the moves listed in workflow.json (27 role-moves) and deny the rest | 405 combinations; expected allowed=27, engine allowed=27, SQL allowed=27; engine==expected=True; SQL==expected=True | **PASS** |
| T13 | Reviewer / outcome flags on practice data | 7 active (open/pending) records with a viewer reviewer are flagged NO_RECRUITER_ASSIGNED and the reviewer has no actions; 5 closed records are flagged CLOSED_OUTCOME_UNSPECIFIED (counts taken independently from the raw CSV) | NO_RECRUITER_ASSIGNED=7; CLOSED_OUTCOME_UNSPECIFIED=5; viewer reviewers have no actions on pending rows=True | **PASS** |

**13 of 13 cases PASS.** Full evidence: `output/validation-log.txt`; machine-readable: `output/validation-results.csv`.
<!-- VALIDATION:END -->

## 9. Limitations

* The practice data carries only the coarse `status`, so the stage of the 10 pending records is an assumption (A4) and the outcome of the 5 closed records is unknown.
* Placeholder dates mean no timing analysis (for example time in stage) is possible.
* Out of scope: login and authentication, notifications, reopening a closed application, multi-step offer approvals, a user interface. Permissions are checked by the engine and the SQLite triggers only.
* The roles in the practice data are generic; mapping them to recruitment roles (A1, A2) is my interpretation.
* Tested with SQLite 3.45 and Python 3.12 only.

## 10. Repository layout

```
input/    originals + CHECKSUMS.sha256          schema/   workflow.json, schema.sql, application.schema.json
src/      engine, CLI, tests, db + docs build   tests/data/ synthetic test inputs
docs/     workflow.md, diagram, permissions CSV output/   results, logs, SQL dump, CHANGES.md
```
