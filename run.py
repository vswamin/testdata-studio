import sys, argparse
from datetime import date
from engine import load, verify, export
from cases import finance, mobile

ap = argparse.ArgumentParser(); ap.add_argument("--run-date", type=date.fromisoformat, default=date.today())
args = ap.parse_args(); failed = 0

for name, mod in (("finance", finance), ("mobile", mobile)):
    case = mod.build(args.run_date); db = load(case)
    sql, funnel = (mod.SQL, mod.FUNNEL) if name == "finance" else mod.sql_parts(case)
    results, target = verify(case, db, sql, funnel)
    export(name, case, results, target, mod.NOTES, mod.NAMES)
    bad = [r for r in results if r[5] != "PASS"]; failed += len(bad)
    print(f"{name}: {len(results)} scenarios, {len(results)-len(bad)} passed, {len(target)} target rows, {sum(map(len, case.rows.values()))} source rows")
    for r in bad: print("  ", r[0], r[5])
    if name == "finance":
        print("   rows surviving if left-join filters go in WHERE:", db.execute(mod.STRICT).fetchone()[0])
sys.exit(1 if failed else 0)
