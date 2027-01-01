"""Web page for the test data generator.  Run: streamlit run app.py"""
import io, zipfile
from datetime import date
from pathlib import Path
import openpyxl, pandas as pd, streamlit as st
from engine import load, verify, export
from cases import finance, mobile
import ai_page

# sheet that identifies each supported mapping
KNOWN = {"ETL_JOINS_FILTERS": ("finance", finance), "Overview_&_Joins": ("mobile", mobile)}

st.set_page_config(page_title="Test Data Studio", layout="wide")
st.title("Test Data Studio")

if st.sidebar.radio("Mode", ["Built-in samples", "AI: any STTM (Claude)"]).startswith("AI"):
    ai_page.show()
    st.stop()

st.header("1. Upload STTM")
up = st.file_uploader("STTM workbook (.xlsx)", type="xlsx")
run_date = st.date_input("Run date", date.today())
if not up:
    st.stop()
try:
    wb = openpyxl.load_workbook(io.BytesIO(up.getvalue()), read_only=True, data_only=True)
except Exception:
    st.error("This file could not be opened as an Excel workbook.")
    st.stop()

st.header("2. Review the mapping")
for tab, ws in zip(st.tabs(wb.sheetnames), wb.worksheets):
    rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
    if rows:
        tab.table(pd.DataFrame(rows[1:], columns=[h or f"col{i}" for i, h in enumerate(rows[0], 1)]))

match = next((KNOWN[s] for s in wb.sheetnames if s in KNOWN), None)
if not match:
    st.warning("This prototype can display a new STTM but cannot generate data for it yet. "
               "That needs the AI reading step.")
    st.stop()
name, mod = match
st.info(f"Recognised as the {name} sample. Rules and SQL are pre-written for it, "
        "so edits made in the uploaded file do not change the generated data.")

st.header("3. Open questions and assumptions")
st.table(pd.DataFrame(mod.NOTES, columns=["Issue in the document", "Assumed"]))
agreed = st.checkbox("I have reviewed these assumptions", key=f"ok_{up.file_id}")

st.header("4. Generate and verify")
if not st.button("Generate test data", type="primary", disabled=not agreed):
    st.caption("Tick the review box, then generate.") if not agreed else None
    if st.session_state.get("done") != (up.file_id, run_date) or not agreed:
        st.stop()
else:
    case = mod.build(run_date)
    db = load(case)
    sql, funnel = (mod.SQL, mod.FUNNEL) if name == "finance" else mod.sql_parts(case)
    results, target = verify(case, db, sql, funnel)
    Path("output").mkdir(exist_ok=True)
    export(name, case, results, target, mod.NOTES, mod.NAMES)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        for p in (f"output/{name}_test_data.xlsx", f"output/{name}_inserts.sql"):
            f.write(p, Path(p).name)
        f.writestr(f"{name}_query_duckdb.sql", sql)
    st.session_state.update(done=(up.file_id, run_date), results=results, target=target, zip=z.getvalue())

results = st.session_state["results"]
passed = sum(r[5] == "PASS" for r in results)
a, b, c = st.columns(3)
a.metric("Scenarios", len(results)); b.metric("Passed", passed); c.metric("Failed", len(results) - passed)
st.dataframe(pd.DataFrame(results, columns=["ID", "Key", "Scenario", "Expected", "Actual", "Result"]), hide_index=True)
st.subheader("Target output")
st.dataframe(pd.DataFrame(st.session_state["target"]), hide_index=True)
st.download_button("Download Excel, inserts and query", st.session_state["zip"], f"{name}_test_data.zip")
