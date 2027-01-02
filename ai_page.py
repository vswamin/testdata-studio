"""Screens for the AI flow."""
import json, os, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pandas as pd, streamlit as st
import ai

def wait_for(label, job):
    """Run a slow call in the background and show the stage and elapsed time."""
    stage, start = [label], time.time()
    with ThreadPoolExecutor(1) as pool, st.status(label, expanded=False) as status:
        future = pool.submit(job, lambda msg: stage.__setitem__(0, msg))
        while not future.done():
            status.update(label=f"{stage[0]}... {int(time.time() - start)}s elapsed. Please keep this page open.")
            time.sleep(1)
        try:
            result = future.result()
        except Exception:
            status.update(label="Stopped with an error", state="error"); raise
        status.update(label=f"Done in {int(time.time() - start)}s", state="complete")
    return result

def show():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        st.error("Set the ANTHROPIC_API_KEY environment variable, then restart the app."); return
    import anthropic
    client = anthropic.Anthropic()
    st.header("1. Upload STTM")
    up = st.file_uploader("STTM workbook (.xlsx)", type="xlsx", key="ai_up")
    st.caption("The file's contents are sent to the Anthropic API. Use dummy or approved documents only.")
    if not up: return
    if st.session_state.get("file") != up.file_id:
        for k in ("rules", "out"): st.session_state.pop(k, None)
        st.session_state.file = up.file_id
    try:
        if st.button("Read with Claude", type="primary"):
            sttm = ai.workbook_text(up.getvalue())
            st.session_state.rules = wait_for("Claude is reading the mapping", lambda _: ai.extract_rules(client, sttm))
            st.session_state.pop("out", None)
        if "rules" not in st.session_state: return
        st.header("2. Review and correct the rules")
        edited = st.text_area("Rules (editable)", json.dumps(st.session_state.rules, indent=2), height=350, key=f"r{up.file_id}")
        st.subheader("Open questions")
        st.table(pd.DataFrame(st.session_state.rules.get("questions", [])))
        notes = st.text_area("Your answers (optional)", key=f"n{up.file_id}")
        run_date = st.date_input("Run date", date.today(), key="ai_date")
        if st.button("Approve and generate"):
            rules = json.loads(edited)
            st.session_state.out = wait_for("Starting", lambda say: ai.run(client, rules, notes, run_date, say))
        if "out" not in st.session_state: return
        spec, results, repairs = st.session_state.out
        st.header("3. Results")
        passed = sum(r["Result"] == "PASS" for r in results)
        st.write(f"**{passed} of {len(results)} checks passed** after {repairs} repair round(s).")
        st.warning("A pass means the data and SQL agree with the expected results Claude wrote. Check both against your mapping.")
        st.dataframe(pd.DataFrame(results), hide_index=True)
        found = ai.probe(spec)
        if found:
            st.subheader("Duplicate-record findings")
            st.table(pd.DataFrame(found))
        with st.expander("SQL used"): st.code(spec["target_sql"], language="sql")
        st.download_button("Download Excel", ai.to_excel(spec, results), "test_data.xlsx")
        st.download_button("Download SQL", ai.to_sql(spec), "test_data.sql")
    except Exception as e:
        st.error(f"{type(e).__name__}: {e}")
