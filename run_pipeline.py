"""CLI for the candidate workflow (standard library only).

  python src/run_pipeline.py run   --input input/practice-data.csv --out-dir output
  python src/run_pipeline.py check --role agent --from OFFER --to HIRED

Exit codes: 0 = processed / allowed, 1 = transition denied, 2 = file-level input error.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_engine import InputError, Workflow, process_records, read_records, write_outputs  # noqa: E402

DEFAULT_WORKFLOW = Path(__file__).resolve().parent.parent / "schema" / "workflow.json"


def cmd_run(args):
    wf = Workflow.load(args.workflow)
    try:
        records = read_records(args.input)
    except InputError as exc:
        print(f"ERROR {exc}")
        print("No output written.")
        return 2
    rows = process_records(records, wf)
    write_outputs(rows, args.out_dir)
    valid = sum(r["validation_result"] == "VALID" for r in rows)
    print(f"input={args.input}")
    print(f"records_in={len(records)} records_out={len(rows)} valid={valid} invalid={len(rows) - valid}")
    codes = Counter(c for r in rows for c in (r["errors"].split("|") + r["warnings"].split("|")) if c)
    for code, n in sorted(codes.items()):
        print(f"  {code}: {n}")
    flags = Counter(c for r in rows for c in r["flags"].split("|") if c)
    for code, n in sorted(flags.items()):
        print(f"  flag {code}: {n}")
    res = Counter(r["state_resolution"] for r in rows if r["state_resolution"])
    for code, n in sorted(res.items()):
        print(f"  state_resolution {code}: {n}")
    print(f"written: {Path(args.out_dir) / 'workflow-output.csv'} and workflow-output.json")
    return 0


def cmd_check(args):
    wf = Workflow.load(args.workflow)
    ok, reason = wf.can_transition(args.role, args.from_state, args.to_state)
    print(f"{'ALLOWED' if ok else 'DENIED'} role={args.role} {args.from_state}->{args.to_state} reason={reason}")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflow", default=str(DEFAULT_WORKFLOW))
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="process an input file into workflow output")
    r.add_argument("--input", required=True)
    r.add_argument("--out-dir", default="output")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check", help="check whether a role may make one transition")
    c.add_argument("--role", required=True)
    c.add_argument("--from", dest="from_state", required=True)
    c.add_argument("--to", dest="to_state", required=True)
    c.set_defaults(fn=cmd_check)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
