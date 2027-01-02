"""Offline test of the pipeline with a scripted stand-in for Claude. Checks the plumbing, not AI quality."""
import copy, io, json, sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openpyxl, ai

BASE = "FROM CLM JOIN POL ON CLM.POLICY_ID=POL.POLICY_ID"
def scen(i, desc, amt, n=1, values=None, dropped=None, status="APPROVED"):
    return {"id": i, "description": desc, "expect_rows": n, "expect_values": values or {}, "dropped_at": dropped,
            "rows": {"CLM": [{"CLAIM_ID": i, "POLICY_ID": f"P-{i}", "CLAIM_STATUS": status, "CLAIM_AMT": amt}],
                     "POL": [{"POLICY_ID": f"P-{i}", "DEDUCTIBLE": 1000}]}}
GOOD = {"tables": {"CLM": [["CLAIM_ID","VARCHAR"],["POLICY_ID","VARCHAR"],["CLAIM_STATUS","VARCHAR"],["CLAIM_AMT","DOUBLE"]],
                   "POL": [["POLICY_ID","VARCHAR"],["DEDUCTIBLE","DOUBLE"]]},
        "target_sql": f"SELECT CLAIM_ID, GREATEST(CLAIM_AMT-DEDUCTIBLE,0) PAYABLE_AMT {BASE} WHERE CLAIM_STATUS='APPROVED'",
        "funnel": [{"step": "status", "sql": "SELECT * FROM CLM WHERE CLAIM_STATUS='APPROVED'"}, {"step": "policy", "sql": f"SELECT 1 {BASE} WHERE CLAIM_STATUS='APPROVED'"}],
        "scenarios": [scen("S1", "base", 5000, values={"PAYABLE_AMT": 4000}), scen("S2", "below deductible", 500, values={"PAYABLE_AMT": 0}),
                      scen("S3", "rejected", 5000, 0, dropped="status", status="REJECTED")], "questions": []}
BUGGY = copy.deepcopy(GOOD); BUGGY["target_sql"] = GOOD["target_sql"].replace("GREATEST(CLAIM_AMT-DEDUCTIBLE,0)", "CLAIM_AMT-DEDUCTIBLE")
CHEAT = copy.deepcopy(BUGGY); CHEAT["scenarios"][1]["expect_values"] = {"PAYABLE_AMT": -500}

class Fake:
    def __init__(self, *replies): self.replies = list(replies); self.messages = self
    @contextmanager
    def stream(self, **kw):
        msg = NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(self.replies.pop(0)))])
        yield NS(get_final_message=lambda: msg)

if __name__ == "__main__":
    spec, res, n = ai.run(Fake(BUGGY, GOOD), {}); assert n == 1 and all(r["Result"] == "PASS" for r in res), res
    spec, res, n = ai.run(Fake(BUGGY, CHEAT, CHEAT), {}); assert n == 2 and res[1]["Result"] == "FAIL", "expected values must stay locked"
    evil = GOOD | {"target_sql": "SELECT * FROM read_csv('/etc/passwd')"}
    assert all(r["Result"] == "FAIL" for r in ai.check(evil)), "file access must be blocked"
    spec, res, _ = ai.run(Fake(GOOD), {}); openpyxl.load_workbook(io.BytesIO(ai.to_excel(spec, res))); assert "INSERT INTO CLM" in ai.to_sql(spec)
    book = openpyxl.load_workbook(io.BytesIO(ai.to_excel(spec, res)))
    assert "Expected values" in [c.value for c in book["Scenarios"][1]] and "Duplicate_Checks" in book.sheetnames
    assert {f["Table"] for f in ai.probe(spec)} == {"CLM", "POL"}
    ai.database({}, {}).execute(ai.to_sql(spec))          # the whole script, CREATE TABLE included, must run
    clash = copy.deepcopy(GOOD)
    for s in clash["scenarios"]: s["rows"]["CLM"][0]["POLICY_ID"] = s["rows"]["POL"][0]["POLICY_ID"] = "P1"
    assert ai.check(clash)[-1]["Result"] == "FAIL", "reused keys must be reported"
    print("all pipeline tests passed")
