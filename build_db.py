"""Build the SQLite database from schema/schema.sql + schema/workflow.json.

  python src/build_db.py                       # creates output/candidate_workflow_dump.sql
  python src/build_db.py --load output/workflow-output.csv

Applications are loaded only when the record is VALID. workflow_state is stored only when the
state is known (state_resolution = exact/provided); assumed or unspecified states are stored as
NULL so the database never contains an invented fact.
"""
import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build_database(db_path=":memory:", workflow_path=ROOT / "schema" / "workflow.json",
                   schema_path=ROOT / "schema" / "schema.sql", load_csv=None):
    wf = json.loads(Path(workflow_path).read_text(encoding="utf-8"))
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(Path(schema_path).read_text(encoding="utf-8"))
    con.executemany("INSERT INTO actor_role VALUES (?,?,?)",
                    [(r, v["side"], v["description"]) for r, v in wf["roles"].items()])
    con.executemany("INSERT INTO workflow_state VALUES (?,?,?,?,?,?)",
                    [(s, v["coarse_status"], int(v["terminal"]), v["holder"],
                      v["recruiter_label"], v["candidate_label"]) for s, v in wf["states"].items()])
    for t in wf["transitions"]:
        con.execute("INSERT INTO transition VALUES (?,?,?,?)", (t["id"], t["action"], t["from"], t["to"]))
        con.executemany("INSERT INTO transition_permission VALUES (?,?)", [(t["id"], r) for r in t["roles"]])
    if load_csv:
        with open(load_csv, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["validation_result"] != "VALID":
                    continue
                known = r["state_resolution"] in ("exact", "provided")
                con.execute(
                    "INSERT INTO application VALUES (?,?,?,?,?,?,?)",
                    (r["application_id"], r["role"], r["status"],
                     r["workflow_state"] if known else None,
                     r["submitted_date"], r["submitted_date_iso"] or None, r["reviewer_role"]))
    con.commit()
    return con


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--load", default=None, help="workflow-output.csv to load into application")
    ap.add_argument("--dump", default=str(ROOT / "output" / "candidate_workflow_dump.sql"))
    args = ap.parse_args()
    con = build_database(load_csv=args.load)
    Path(args.dump).parent.mkdir(parents=True, exist_ok=True)
    Path(args.dump).write_text("\n".join(con.iterdump()) + "\n", encoding="utf-8")
    n = con.execute("SELECT COUNT(*) FROM application").fetchone()[0]
    print(f"database built in memory; applications loaded={n}; dump written to {args.dump}")


if __name__ == "__main__":
    sys.exit(main())
