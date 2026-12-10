# What changed between input and output

`input/practice-data.csv` (24 rows) was **not modified**. A working copy of its rows was processed into `output/workflow-output.csv`.

* **Kept as supplied:** the 5 original columns, same order, same values (checked in T01).
* **Added columns:** `validation_result`, `errors`, `warnings`, `submitted_date_iso`, `workflow_state`, `state_resolution`, `recruiter_label`, `candidate_label`, `role_actions`, `reviewer_actions`, `flags`.
* **Not replaced:** `submitted_date` placeholders ("Submitted Date N") stay as they are; `submitted_date_iso` is blank and each row carries `W_DATE_NOT_ISO`.
* **Not invented:** the 5 `closed` records have a blank `workflow_state` because the outcome is not in the data.
* **Assumed (and labelled):** the 10 `pending` records are placed at SCREENING with `state_resolution = assumed_entry_stage`.
* **Flagged:** 7 open/pending records have a viewer-only reviewer (`NO_RECRUITER_ASSIGNED`).
