"""Candidate workflow engine (SWYNEX Task 1, synthetic practice project).

Pure standard library. Loads schema/workflow.json and provides:
  * Workflow.can_transition(role, from_state, to_state)  -> (allowed, reason_code)
  * Workflow.allowed_actions(role, state)                -> [(action, to_state), ...]
  * validate_record(...)                                 -> (errors, warnings)
  * process_records(...)                                 -> list of output rows

Design rule: default DENY. A move is allowed only if a transition row exists for
(from_state, to_state) AND the acting role is listed on that transition.
"""
import csv
import json
import re
from datetime import datetime
from pathlib import Path

REQUIRED_FIELDS = ["application_id", "role", "status", "submitted_date", "reviewer_role"]
OPTIONAL_FIELDS = ["workflow_state"]  # lets a caller supply the exact stage (synthetic tests)
ID_PATTERN = re.compile(r"^APPLICATION-\d{4}$")
ISO_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}"
    r"([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$"
)

OUTPUT_COLUMNS = REQUIRED_FIELDS + [
    "validation_result", "errors", "warnings", "submitted_date_iso",
    "workflow_state", "state_resolution", "recruiter_label", "candidate_label",
    "role_actions", "reviewer_actions", "flags",
]


class InputError(Exception):
    """File-level problem (empty file, missing columns, unreadable)."""

    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code


class Workflow:
    def __init__(self, definition):
        self.d = definition
        self.roles = definition["roles"]
        self.states = definition["states"]
        self.transitions = definition["transitions"]
        self._index = {}
        for t in self.transitions:
            self._index.setdefault((t["from"], t["to"]), []).append(t)

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    # ---- permission checks -------------------------------------------------
    def can_transition(self, role, from_state, to_state):
        """Return (allowed: bool, reason_code: str)."""
        if role not in self.roles:
            return False, "UNKNOWN_ROLE"
        if from_state not in self.states or to_state not in self.states:
            return False, "UNKNOWN_STATE"
        if self.states[from_state]["terminal"]:
            return False, "TERMINAL_STATE"
        matches = self._index.get((from_state, to_state), [])
        if not matches:
            return False, "NO_SUCH_TRANSITION"
        if any(role in t["roles"] for t in matches):
            return True, "ALLOWED"
        if self.roles[role]["side"] == "read_only":
            return False, "READ_ONLY_ROLE"
        return False, "ROLE_NOT_PERMITTED"

    def allowed_actions(self, role, state):
        if state not in self.states or role not in self.roles:
            return []
        return [(t["action"], t["to"]) for t in self.transitions
                if t["from"] == state and role in t["roles"]]

    def states_for_status(self, status):
        return [s for s, v in self.states.items() if v["coarse_status"] == status]


# ---- record validation ------------------------------------------------------
def is_iso_datetime(text):
    if not ISO_PATTERN.match(text):
        return False
    try:
        datetime.strptime(text[:10], "%Y-%m-%d")  # real calendar date?
    except ValueError:
        return False
    return True


def validate_record(rec, wf, seen_ids):
    """Return (errors, warnings). Errors make the record INVALID; warnings do not."""
    errors, warnings = [], []
    for f in REQUIRED_FIELDS:
        if rec.get(f) is None or str(rec.get(f)).strip() == "":
            errors.append(f"E_MISSING_FIELD:{f}")
    aid = (rec.get("application_id") or "").strip()
    if aid:
        if not ID_PATTERN.match(aid):
            errors.append("E_BAD_ID_FORMAT")
        if aid in seen_ids:
            errors.append("E_DUPLICATE_ID")
    role = (rec.get("role") or "").strip()
    if role and role not in wf.d["input_role_values"]:
        errors.append("E_BAD_ROLE")
    status = (rec.get("status") or "").strip()
    if status and status not in wf.d["input_status_values"]:
        errors.append("E_BAD_STATUS")
    rrole = (rec.get("reviewer_role") or "").strip()
    if rrole and rrole not in wf.d["input_reviewer_role_values"]:
        errors.append("E_BAD_REVIEWER_ROLE")
    state = (rec.get("workflow_state") or "").strip()
    if state:
        if state not in wf.states:
            errors.append("E_BAD_STATE")
        elif status in wf.d["input_status_values"] and wf.states[state]["coarse_status"] != status:
            errors.append("E_STATE_STATUS_MISMATCH")
    date = (rec.get("submitted_date") or "").strip()
    if date and not is_iso_datetime(date):
        warnings.append("W_DATE_NOT_ISO")  # data dictionary says ISO; value is a placeholder
    return errors, warnings


def resolve_state(rec, wf):
    """Return (state_or_empty, resolution_code). Never invents a closed outcome."""
    given = (rec.get("workflow_state") or "").strip()
    if given:
        return given, "provided"
    status = rec["status"].strip()
    if status == "open":
        return wf.d["entry_state_for_status"]["open"], "exact"
    if status == "pending":
        return wf.d["entry_state_for_status"]["pending"], "assumed_entry_stage"
    return "", "terminal_outcome_unspecified"


def _fmt_actions(pairs):
    return "; ".join(f"{a}->{s}" for a, s in pairs) if pairs else "(none)"


def process_records(records, wf):
    out, seen = [], set()
    for rec in records:
        row = {f: (rec.get(f) if rec.get(f) is not None else "") for f in REQUIRED_FIELDS}
        errors, warnings = validate_record(rec, wf, seen)
        aid = (rec.get("application_id") or "").strip()
        if aid:
            seen.add(aid)
        row["errors"] = "|".join(errors)
        row["warnings"] = "|".join(warnings)
        row["validation_result"] = "INVALID" if errors else "VALID"
        date = (rec.get("submitted_date") or "").strip()
        row["submitted_date_iso"] = date if date and is_iso_datetime(date) else ""
        for c in ["workflow_state", "state_resolution", "recruiter_label", "candidate_label",
                  "role_actions", "reviewer_actions", "flags"]:
            row[c] = ""
        if not errors:
            state, resolution = resolve_state(rec, wf)
            row["workflow_state"], row["state_resolution"] = state, resolution
            flags = []
            if state:
                s = wf.states[state]
                row["recruiter_label"], row["candidate_label"] = s["recruiter_label"], s["candidate_label"]
                row["role_actions"] = _fmt_actions(wf.allowed_actions(rec["role"].strip(), state))
                row["reviewer_actions"] = _fmt_actions(wf.allowed_actions(rec["reviewer_role"].strip(), state))
            else:  # closed, outcome not recorded: terminal whatever the outcome
                row["recruiter_label"], row["candidate_label"] = "Closed (outcome not recorded)", "Closed"
                row["role_actions"] = row["reviewer_actions"] = "(none - terminal)"
                flags.append("CLOSED_OUTCOME_UNSPECIFIED")
            if rec["status"].strip() != "closed" and rec["reviewer_role"].strip() == "viewer":
                flags.append("NO_RECRUITER_ASSIGNED")  # active application, reviewer is read-only
            row["flags"] = "|".join(flags)
        out.append(row)
    return out


# ---- file I/O ---------------------------------------------------------------
def read_records(path):
    """Read .csv or .json into a list of dicts of strings. Raises InputError."""
    p = Path(path)
    if not p.exists():
        raise InputError("INPUT_NOT_FOUND", str(p))
    try:
        if p.suffix.lower() == ".json":
            data = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise InputError("INPUT_BAD_FORMAT", "JSON root must be a list of objects")
            records = [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in data]
            columns = set().union(*[r.keys() for r in records]) if records else set()
        else:
            with p.open(newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                columns = set(reader.fieldnames or [])
                records = list(reader)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError("INPUT_UNREADABLE", str(exc))
    if not records:
        raise InputError("INPUT_EMPTY", "no data rows found")
    missing = [f for f in REQUIRED_FIELDS if f not in columns]
    if missing:
        raise InputError("INPUT_MISSING_COLUMNS", ",".join(missing))
    return records


def write_outputs(rows, out_dir, stem="workflow-output"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{stem}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (out / f"{stem}.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
