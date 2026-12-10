"""Run all validation cases and record expected vs observed vs evidence.

  python src/run_validation.py

Writes:
  output/validation-results.csv   (same columns as input/validation-template.csv)
  output/validation-log.txt       (commands, raw outputs, per-check results)
  output/workflow-output.csv/json (from T01, the real practice-data run)
and refreshes the validation table in README.md between the VALIDATION markers.

'observed' is computed from real runs. pass_fail is PASS only when the observed result
satisfies the check; the expected values for T12/T13 are derived independently from
workflow.json / the raw CSV, not from the engine under test.
"""
import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from build_db import build_database  # noqa: E402
from workflow_engine import Workflow  # noqa: E402

PY = sys.executable
CLI = "src/run_pipeline.py"
LOG, RESULTS = [], []
TMP = Path(tempfile.mkdtemp(prefix="wf_validation_"))


def sh(args):
    """Run the CLI from the repo root; return (exit_code, combined_output)."""
    cmd = [PY, *args]
    shown = "python " + " ".join(args)
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = (p.stdout + p.stderr).rstrip()
    shown = shown.replace(str(TMP), "<tmp>")
    out = out.replace(str(TMP), "<tmp>")
    LOG.append(f"$ {shown}\n{out}\n[exit code {p.returncode}]")
    return p.returncode, out


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def record(tid, name, expected, observed, passed, evidence, checks):
    RESULTS.append({"test_id": tid, "test_case": name, "expected": expected, "observed": observed,
                    "pass_fail": "PASS" if passed else "FAIL", "evidence": evidence})
    LOG.append("checks: " + " | ".join(f"{'ok' if ok else 'FAIL'}: {c}" for c, ok in checks))
    LOG.append(f"RESULT {tid}: {'PASS' if passed else 'FAIL'}\n")


def header(tid, name):
    LOG.append(f"{'=' * 78}\n{tid} - {name}\n{'=' * 78}")


def main():
    wf = Workflow.load(ROOT / "schema" / "workflow.json")
    wfd = json.loads((ROOT / "schema" / "workflow.json").read_text())
    LOG.append(f"Validation log - python {sys.version.split()[0]}, sqlite {sqlite3.sqlite_version}\n")
    tmp = TMP

    # ---- T01 normal input ----------------------------------------------------------
    header("T01", "Normal input")
    code, out = sh([CLI, "run", "--input", "input/practice-data.csv", "--out-dir", "output"])
    src_rows = read_csv(ROOT / "input" / "practice-data.csv")
    out_rows = read_csv(ROOT / "output" / "workflow-output.csv")
    orig_cols = ["application_id", "role", "status", "submitted_date", "reviewer_role"]
    same = [{c: r[c] for c in orig_cols} for r in out_rows] == src_rows
    res = Counter(r["validation_result"] for r in out_rows)
    warn = sum("W_DATE_NOT_ISO" in r["warnings"] for r in out_rows)
    checks = [("exit code 0", code == 0), ("24 records in", len(src_rows) == 24),
              ("24 records out", len(out_rows) == 24), ("24 VALID / 0 INVALID", res == Counter(VALID=24)),
              ("original 5 columns identical to input, same order", same),
              ("24 W_DATE_NOT_ISO warnings, dates kept as-is", warn == 24)]
    observed = (f"exit {code}; {len(src_rows)} in, {len(out_rows)} out; VALID={res['VALID']} INVALID={res['INVALID']}; "
                f"original columns identical={same}; W_DATE_NOT_ISO={warn}")
    record("T01", "Normal input",
           "Exit 0; 24 records in, 24 out; all 24 VALID; original 5 columns unchanged; 24 placeholder-date warnings (value kept, not replaced)",
           observed, all(ok for _, ok in checks), "output/validation-log.txt [T01]; output/workflow-output.csv", checks)

    # ---- T02 empty input -----------------------------------------------------------
    header("T02", "Missing or empty input")
    d = tmp / "empty"
    code, out = sh([CLI, "run", "--input", "tests/data/empty.csv", "--out-dir", str(d)])
    wrote = d.exists() and any(d.iterdir())
    checks = [("exit code 2", code == 2), ("INPUT_EMPTY reported", "INPUT_EMPTY" in out), ("no output files written", not wrote)]
    record("T02", "Missing or empty input",
           "Header-only file is rejected: exit 2, message INPUT_EMPTY, no output files written",
           f"exit {code}; INPUT_EMPTY in message={'INPUT_EMPTY' in out}; output files written={wrote}",
           all(ok for _, ok in checks), "output/validation-log.txt [T02]; tests/data/empty.csv", checks)

    # ---- T03 constraint violation --------------------------------------------------
    header("T03", "Constraint violation")
    d = tmp / "violation"
    code, out = sh([CLI, "run", "--input", "tests/data/violation.csv", "--out-dir", str(d)])
    rows = read_csv(d / "workflow-output.csv")
    got = {r["application_id"] + "#" + str(i): r["errors"] for i, r in enumerate(rows)}
    errs = [r["errors"] for r in rows]
    want = ["", "E_BAD_ROLE", "E_BAD_STATUS", "E_BAD_REVIEWER_ROLE", "E_BAD_ID_FORMAT", "E_DUPLICATE_ID"]
    checks = [("exit code 0 (file processed)", code == 0), ("error codes per row match", errs == want),
              ("exactly 1 VALID, 5 INVALID", Counter(r["validation_result"] for r in rows) == Counter(VALID=1, INVALID=5)),
              ("invalid rows get no workflow_state", all(r["workflow_state"] == "" for r in rows if r["validation_result"] == "INVALID"))]
    record("T03", "Constraint violation",
           "6 synthetic rows: 1 VALID; 5 INVALID with E_BAD_ROLE, E_BAD_STATUS, E_BAD_REVIEWER_ROLE, E_BAD_ID_FORMAT, E_DUPLICATE_ID (one each); invalid rows get no workflow state",
           "errors per row = " + str(errs), all(ok for _, ok in checks),
           "output/validation-log.txt [T03]; tests/data/violation.csv", checks)

    # ---- T04 missing value inside a record -----------------------------------------
    header("T04", "Missing value in a record")
    d = tmp / "missing"
    code, out = sh([CLI, "run", "--input", "tests/data/missing-value.csv", "--out-dir", str(d)])
    rows = read_csv(d / "workflow-output.csv")
    checks = [("row 2 INVALID with E_MISSING_FIELD:status", rows[1]["errors"] == "E_MISSING_FIELD:status"),
              ("row 3 INVALID with E_MISSING_FIELD:reviewer_role", rows[2]["errors"] == "E_MISSING_FIELD:reviewer_role"),
              ("blank status NOT silently filled", rows[1]["status"] == ""),
              ("blank reviewer_role NOT silently filled", rows[2]["reviewer_role"] == ""),
              ("row 1 still VALID", rows[0]["validation_result"] == "VALID")]
    record("T04", "Missing value in a record",
           "Blank status and blank reviewer_role are flagged E_MISSING_FIELD; blanks stay blank in the output (no silent replacement); the complete row stays VALID",
           f"row errors = {[r['errors'] for r in rows]}; status of row 2 = '{rows[1]['status']}'; reviewer_role of row 3 = '{rows[2]['reviewer_role']}'",
           all(ok for _, ok in checks), "output/validation-log.txt [T04]; tests/data/missing-value.csv", checks)

    # ---- T05..T09 transition permissions (CLI) -------------------------------------
    cases = [
        ("T05", "Permission allowed", "recruiter", "SCREENING", "SHORTLISTED", 0, "ALLOWED",
         "Recruiter may move SCREENING -> SHORTLISTED: exit 0, ALLOWED"),
        ("T06", "Permission denied: agent cannot accept offer", "agent", "OFFER", "HIRED", 1, "ROLE_NOT_PERMITTED",
         "Agent may not accept an offer (owner only): exit 1, DENIED ROLE_NOT_PERMITTED"),
        ("T07", "Viewer is read-only", "viewer", "SUBMITTED", "SCREENING", 1, "READ_ONLY_ROLE",
         "Viewer move is denied: exit 1, DENIED READ_ONLY_ROLE"),
        ("T08", "Illegal skip of stages", "recruiter", "SUBMITTED", "OFFER", 1, "NO_SUCH_TRANSITION",
         "Skipping stages is denied even for a recruiter: exit 1, DENIED NO_SUCH_TRANSITION"),
        ("T09", "Terminal state has no exits", "recruiter", "HIRED", "SCREENING", 1, "TERMINAL_STATE",
         "Leaving a terminal state is denied: exit 1, DENIED TERMINAL_STATE"),
    ]
    for tid, name, role, frm, to, want_code, want_reason, expected in cases:
        header(tid, name)
        code, out = sh([CLI, "check", "--role", role, "--from", frm, "--to", to])
        checks = [(f"exit code {want_code}", code == want_code), (f"reason {want_reason}", f"reason={want_reason}" in out)]
        extra = ""
        if tid == "T07":
            n = sum(wf.can_transition("viewer", a, b)[0] for a in wf.states for b in wf.states)
            checks.append(("viewer allowed in 0 of 81 state pairs", n == 0))
            extra = f"; viewer allowed in {n} of {len(wf.states) ** 2} state pairs"
        if tid == "T09":
            n = sum(wf.can_transition(r, a, b)[0] for r in wf.roles for a in wf.states if wf.states[a]["terminal"] for b in wf.states)
            checks.append(("0 allowed moves out of HIRED/REJECTED/WITHDRAWN for any role", n == 0))
            extra = f"; allowed moves out of terminal states (all roles) = {n}"
        if extra:
            LOG.append(f"(derived) {extra.lstrip('; ')}")
        record(tid, name, expected, out.splitlines()[0] + f" (exit {code})" + extra, all(ok for _, ok in checks),
               f"output/validation-log.txt [{tid}]", checks)

    # ---- T10 originals untouched + CSV/JSON equivalence ----------------------------
    header("T10", "Original inputs unmodified; JSON input equals CSV input")
    d = tmp / "json"
    code, out = sh([CLI, "run", "--input", "input/mock-input.json", "--out-dir", str(d)])
    same_out = (d / "workflow-output.csv").read_bytes() == (ROOT / "output" / "workflow-output.csv").read_bytes()
    bad = []
    for line in (ROOT / "input" / "CHECKSUMS.sha256").read_text().splitlines():
        digest, name = line.split()
        actual = hashlib.sha256((ROOT / "input" / name).read_bytes()).hexdigest()
        LOG.append(f"sha256 {name}: expected {digest[:12]}... actual {actual[:12]}...")
        if actual != digest:
            bad.append(name)
    checks = [("all input checksums unchanged after every run", not bad), ("JSON input gives byte-identical output to CSV input", same_out)]
    record("T10", "Original inputs unmodified; JSON input equals CSV input",
           "SHA-256 of every file in input/ equals the checksum recorded before any run; mock-input.json produces byte-identical output to practice-data.csv",
           f"changed input files = {bad or 'none'}; JSON output identical to CSV output = {same_out}",
           all(ok for _, ok in checks), "output/validation-log.txt [T10]; input/CHECKSUMS.sha256", checks)

    # ---- T11 SQL schema enforces the rules -----------------------------------------
    header("T11", "SQL schema enforces permissions and constraints")
    con = build_database()
    con.execute("INSERT INTO application VALUES ('APPLICATION-9201','owner','pending','OFFER','2026-01-05','2026-01-05','recruiter')")

    def attempt(label, sql, params=()):
        try:
            con.execute(sql, params)
            LOG.append(f"{label}: accepted")
            return True, "accepted"
        except sqlite3.IntegrityError as exc:
            LOG.append(f"{label}: BLOCKED ({exc})")
            return False, str(exc)

    hist = "INSERT INTO application_history(application_id, from_state, to_state, actor_role) VALUES ('APPLICATION-9201', ?, ?, ?)"
    a_ok, _ = attempt("agent OFFER->HIRED", hist, ("OFFER", "HIRED", "agent"))
    v_ok, _ = attempt("viewer OFFER->HIRED", hist, ("OFFER", "HIRED", "viewer"))
    s_ok, _ = attempt("owner INTERVIEW->HIRED with wrong from_state", hist, ("INTERVIEW", "HIRED", "owner"))
    o_ok, _ = attempt("owner OFFER->HIRED", hist, ("OFFER", "HIRED", "owner"))
    state = con.execute("SELECT workflow_state, status FROM application WHERE application_id='APPLICATION-9201'").fetchone()
    t_ok, _ = attempt("terminal HIRED->SCREENING", hist, ("HIRED", "SCREENING", "recruiter"))
    id_ok, _ = attempt("bad application_id", "INSERT INTO application VALUES ('APP-1','owner','open','SUBMITTED','x',NULL,'recruiter')")
    role_ok, _ = attempt("bad role", "INSERT INTO application VALUES ('APPLICATION-9202','hacker','open','SUBMITTED','x',NULL,'recruiter')")
    mm_ok, _ = attempt("status/state mismatch", "INSERT INTO application VALUES ('APPLICATION-9203','owner','closed','SUBMITTED','x',NULL,'recruiter')")
    LOG.append(f"final state of APPLICATION-9201 = {state}")
    checks = [("agent accept blocked", not a_ok), ("viewer accept blocked", not v_ok), ("wrong from_state blocked", not s_ok),
              ("owner accept accepted", o_ok), ("state/status updated to HIRED/closed", state == ("HIRED", "closed")),
              ("exit from terminal blocked", not t_ok), ("bad id blocked", not id_ok), ("bad role blocked", not role_ok),
              ("status/state mismatch blocked", not mm_ok)]
    record("T11", "SQL schema enforces permissions and constraints",
           "Triggers/CHECKs block: agent accept, viewer accept, wrong from_state, exit from terminal, bad id, bad role, status/state mismatch. Owner accept succeeds and sets workflow_state=HIRED, status=closed",
           f"blocked={sum(not x for x in (a_ok, v_ok, s_ok, t_ok, id_ok, role_ok, mm_ok))} of 7 bad operations; owner accept accepted={o_ok}; final state/status={state}",
           all(ok for _, ok in checks), "output/validation-log.txt [T11]; schema/schema.sql", checks)

    # ---- T12 engine vs SQL vs independent expectation over every combination --------
    header("T12", "Exhaustive matrix: engine = SQL = workflow.json")
    expected_set = {(r, t["from"], t["to"]) for t in wfd["transitions"] for r in t["roles"]}
    con = build_database()
    con.isolation_level = None
    py_set, sql_set = set(), set()
    for role in wf.roles:
        for frm in wf.states:
            for to in wf.states:
                if wf.can_transition(role, frm, to)[0]:
                    py_set.add((role, frm, to))
                con.execute("SAVEPOINT combo")
                try:
                    con.execute("INSERT INTO application VALUES ('APPLICATION-0001','owner',?,?,'x',NULL,'recruiter')",
                                (wf.states[frm]["coarse_status"], frm))
                    con.execute("INSERT INTO application_history(application_id, from_state, to_state, actor_role) "
                                "VALUES ('APPLICATION-0001', ?, ?, ?)", (frm, to, role))
                    sql_set.add((role, frm, to))
                except sqlite3.IntegrityError:
                    pass
                con.execute("ROLLBACK TO combo")
                con.execute("RELEASE combo")
    total = len(wf.roles) * len(wf.states) ** 2
    LOG.append(f"combinations tested = {total}; expected allowed (from workflow.json role lists) = {len(expected_set)}; "
               f"engine allowed = {len(py_set)}; SQL allowed = {len(sql_set)}")
    checks = [(f"{total} combinations tested", total == 405), ("engine == workflow.json", py_set == expected_set),
              ("SQL triggers == workflow.json", sql_set == expected_set)]
    record("T12", "Exhaustive matrix: engine = SQL = workflow.json",
           "For all 5 roles x 9 x 9 state pairs (405), the Python engine and the SQL triggers allow exactly the moves listed in workflow.json (27 role-moves) and deny the rest",
           f"{total} combinations; expected allowed={len(expected_set)}, engine allowed={len(py_set)}, SQL allowed={len(sql_set)}; engine==expected={py_set == expected_set}; SQL==expected={sql_set == expected_set}",
           all(ok for _, ok in checks), "output/validation-log.txt [T12]", checks)

    # ---- T13 data-quality flags counted independently from the raw CSV ---------------
    header("T13", "Reviewer / outcome flags on practice data")
    raw = read_csv(ROOT / "input" / "practice-data.csv")
    want_nr = sum(r["status"] != "closed" and r["reviewer_role"] == "viewer" for r in raw)
    want_closed = sum(r["status"] == "closed" for r in raw)
    out_rows = read_csv(ROOT / "output" / "workflow-output.csv")
    got_nr = sum("NO_RECRUITER_ASSIGNED" in r["flags"] for r in out_rows)
    got_closed = sum("CLOSED_OUTCOME_UNSPECIFIED" in r["flags"] for r in out_rows)
    stalled_ok = all(r["reviewer_actions"] == "(none)" for r in out_rows if "NO_RECRUITER_ASSIGNED" in r["flags"] and r["status"] == "pending")
    LOG.append(f"counted straight from input/practice-data.csv: active+viewer={want_nr}, closed={want_closed}")
    checks = [("NO_RECRUITER_ASSIGNED count matches raw count", got_nr == want_nr),
              ("CLOSED_OUTCOME_UNSPECIFIED count matches raw count", got_closed == want_closed),
              ("viewer-reviewed pending rows offer reviewer no actions", stalled_ok)]
    record("T13", "Reviewer / outcome flags on practice data",
           f"{want_nr} active (open/pending) records with a viewer reviewer are flagged NO_RECRUITER_ASSIGNED and the reviewer has no actions; {want_closed} closed records are flagged CLOSED_OUTCOME_UNSPECIFIED (counts taken independently from the raw CSV)",
           f"NO_RECRUITER_ASSIGNED={got_nr}; CLOSED_OUTCOME_UNSPECIFIED={got_closed}; viewer reviewers have no actions on pending rows={stalled_ok}",
           all(ok for _, ok in checks), "output/validation-log.txt [T13]; output/workflow-output.csv", checks)

    # ---- write results ---------------------------------------------------------------
    fields = ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]
    with open(ROOT / "output" / "validation-results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(RESULTS)
    passed = sum(r["pass_fail"] == "PASS" for r in RESULTS)
    LOG.append(f"SUMMARY: {passed} of {len(RESULTS)} validation cases PASS")
    (ROOT / "output" / "validation-log.txt").write_text("\n".join(x for x in LOG if x is not None) + "\n", encoding="utf-8")

    # refresh README table
    readme = ROOT / "README.md"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        a, b = "<!-- VALIDATION:START -->", "<!-- VALIDATION:END -->"
        if a in text and b in text:
            esc = lambda s: s.replace("|", "\\|")
            table = ["| ID | Test case | Expected | Observed | Result |", "|---|---|---|---|---|"]
            for r in RESULTS:
                table.append(f"| {r['test_id']} | {esc(r['test_case'])} | {esc(r['expected'])} | {esc(r['observed'])} | **{r['pass_fail']}** |")
            table.append("")
            table.append(f"**{passed} of {len(RESULTS)} cases PASS.** Full evidence: `output/validation-log.txt`; machine-readable: `output/validation-results.csv`.")
            text = text[:text.index(a) + len(a)] + "\n" + "\n".join(table) + "\n" + text[text.index(b):]
            readme.write_text(text, encoding="utf-8")
    print(f"{passed} of {len(RESULTS)} validation cases PASS")
    for r in RESULTS:
        print(f"  {r['test_id']} {r['pass_fail']}  {r['test_case']}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
