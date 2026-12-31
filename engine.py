"""Shared engine: load generated rows, run the mapping SQL, check each scenario, export."""
import duckdb, openpyxl
from openpyxl.styles import Font, PatternFill

class Case:
    def __init__(self, schema):
        self.schema = schema                       # {table: "col type, ..."}
        self.rows = {t: [] for t in schema}
        self.scen = []                             # (id, key, description, expected)
    def add(self, table, **row):
        cols = [c.split()[0] for c in self.schema[table].split(",")]
        assert set(row) <= set(cols), (table, set(row) - set(cols))
        self.rows[table].append([row.get(c) for c in cols])

def load(case):
    db = duckdb.connect()
    for t, ddl in case.schema.items():
        db.execute(f"CREATE TABLE {t} ({ddl})")
        if case.rows[t]:
            db.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(case.rows[t][0]))})", case.rows[t])
    return db

def query(db, sql):
    cur = db.execute(sql)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]

def same(a, b):
    if isinstance(b, float): return a is not None and abs(float(a) - b) < 0.005
    return str(a) == str(b)

def verify(case, db, target_sql, funnel):
    """funnel = [(step name, sql returning surviving scenario keys)] in join order."""
    target = {r["SK"]: r for r in query(db, target_sql)}
    alive = [(n, {r[0] for r in db.execute(s).fetchall()}) for n, s in funnel]
    results = []
    for sid, key, desc, exp in case.scen:
        row, problems = target.get(key), []
        dropped = next((n for n, keys in alive if key not in keys), None)
        if "dropped_at" in exp:
            if row is not None or dropped != exp["dropped_at"]:
                problems.append(f"expected drop at {exp['dropped_at']}, got {dropped or 'loaded'}")
            actual = f"Filtered out at: {dropped}" if row is None else "Loaded"
        elif row is None:
            problems.append(f"unexpectedly filtered out at {dropped}"); actual = f"Filtered out at: {dropped}"
        else:
            problems += [f"{c}: expected {v}, got {row[c]}" for c, v in exp.items() if not same(row[c], v)]
            actual = "Loaded: " + ", ".join(f"{c}={row[c]}" for c in exp)
        wanted = ", ".join(f"{c}={v}" for c, v in exp.items())
        results.append([sid, key, desc, wanted, actual, "PASS" if not problems else "FAIL: " + "; ".join(problems)])
    return results, list(target.values())

def lit(v):
    if v is None: return "NULL"
    if isinstance(v, (int, float)): return str(v)
    return "'" + str(v).replace("'", "''") + "'"

def export(name, case, results, target, notes, names):
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    def sheet(title, head, rows):
        ws = wb.create_sheet(title[:31]); ws.append(head)
        for r in rows: ws.append(list(r))
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(len(str(c.value or "")) for c in col) + 2)
        ws.freeze_panes = "A2"
    sheet("Open_Questions", ["#", "Issue found in the document", "What this version assumed"],
          [(i, *n) for i, n in enumerate(notes, 1)])
    sheet("Scenarios", ["ID", "Key", "Scenario", "Expected", "Actual", "Result"], results)
    for t, ddl in case.schema.items():
        sheet(t, [c.split()[0] for c in ddl.split(",")], case.rows[t])
    if target: sheet("Target_Output", list(target[0]), [list(r.values()) for r in target])
    wb.save(f"output/{name}_test_data.xlsx")
    with open(f"output/{name}_inserts.sql", "w") as f:
        for t, ddl in case.schema.items():
            cols = ", ".join(c.split()[0] for c in ddl.split(","))
            for r in case.rows[t]:
                f.write(f"INSERT INTO {names[t]} ({cols}) VALUES ({', '.join(map(lit, r))});\n")
