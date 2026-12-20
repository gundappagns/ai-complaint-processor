"""Streamlit web app for the complaint processing workflow.

Run:  streamlit run streamlit_app.py
Deploy: Streamlit Community Cloud (see docs/DEPLOYMENT.md). Put API keys in the host's Secrets, never in Git.
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from complaint_processor.exceptions import ProcessingError
from complaint_processor.service import ComplaintService

st.set_page_config(page_title="Complaint & Case Processor", page_icon="📨", layout="wide")

# Streamlit Cloud keeps secrets in st.secrets; mirror them into the environment before settings load.
try:
    for _key in ("LLM_PROVIDER", "OPENAI_API_KEY", "OPENAI_MODEL", "GEMINI_API_KEY", "GEMINI_MODEL",
                 "OLLAMA_HOST", "OLLAMA_MODEL"):
        if _key in st.secrets and _key not in os.environ:
            os.environ[_key] = str(st.secrets[_key])
except Exception:  # no secrets file locally - that is fine
    pass


@st.cache_resource
def get_service() -> ComplaintService:
    return ComplaintService()


svc = get_service()
STATUS_ICON = {"SUCCESS": "✅", "PARTIAL": "⚠️", "FAILED": "❌"}


def show_result(result) -> None:
    st.markdown(f"**Status:** {STATUS_ICON.get(result.status, '')} {result.status}  ·  "
                f"{result.duration_seconds:.2f}s  ·  source `{result.source_file}`")
    for err in result.errors:
        st.warning(err)
    left, right = st.columns(2)
    with left:
        st.subheader("Task 1 - Structured data")
        if result.extraction:
            st.json(result.extraction.model_dump(mode="json"))
    with right:
        st.subheader("Task 2 - Customer email")
        if result.email:
            st.text_input("Subject", result.email.subject, disabled=True)
            st.text_area("Body", result.email.body, height=260, disabled=True)
        elif result.extraction and not result.extraction.is_complaint:
            st.info("Not a complaint - no customer email is drafted.")
    st.subheader("Task 3 - Internal case summary")
    if result.summary:
        s = result.summary
        st.markdown(f"- **Overview:** {s.case_overview}\n- **Key issue:** {s.key_issue}\n"
                    f"- **Action taken:** {s.action_taken}\n- **Current status:** {s.current_status}\n"
                    f"- **Recommended next action:** {s.recommended_next_action}")


st.title("📨 AI Customer Complaint & Case Processing")
st.caption(f"LLM provider: **{svc.provider}**")
if svc.is_offline_mock:
    st.warning("Running on the **offline rule-based mock**, not a real LLM. Set LLM_PROVIDER / an API key "
               "(or use Ollama) to use a real model.")

tab_one, tab_batch, tab_perf, tab_about = st.tabs(
    ["Process a document", "Batch results", "Model performance", "About"])

with tab_one:
    source = st.radio("Input", ["Upload file", "Paste text", "Pick a sample"], horizontal=True)
    result = None
    if source == "Upload file":
        up = st.file_uploader("Complaint document", type=["txt", "pdf", "docx"])
        if up and st.button("Process", type="primary"):
            with st.spinner("Processing..."):
                try:
                    result = svc.process_upload(up.name, up.getvalue())
                except ProcessingError as exc:
                    st.error(str(exc))
    elif source == "Paste text":
        text = st.text_area("Complaint text", height=200, placeholder="Paste a customer complaint here...")
        if st.button("Process", type="primary"):
            if len(text.strip()) < 10:
                st.error("Please paste some text first.")
            else:
                with st.spinner("Processing..."):
                    try:
                        result = svc.process_text(text)
                    except ProcessingError as exc:
                        st.error(str(exc))
    else:
        data_dir = svc.settings.data_dir
        files = sorted(p.name for p in data_dir.glob("*") if p.suffix.lower() in (".txt", ".pdf", ".docx")) \
            if data_dir.is_dir() else []
        if not files:
            st.info(f"No sample files found in {data_dir}.")
        else:
            choice = st.selectbox("Sample document", files)
            if st.button("Process", type="primary"):
                with st.spinner("Processing..."):
                    try:
                        result = svc.process_upload(choice, (data_dir / choice).read_bytes())
                    except ProcessingError as exc:
                        st.error(str(exc))
    if result:
        show_result(result)

with tab_batch:
    rows = svc.load_report()
    if st.button("Run batch on the data/ folder"):
        with st.spinner("Processing every document in data/ ..."):
            try:
                svc.run_batch()
                rows = svc.load_report()
                st.success("Batch finished.")
            except ProcessingError as exc:
                st.error(str(exc))
    if not rows:
        st.info("No report yet. Run the batch above (or `python main.py`).")
    else:
        df = pd.DataFrame(rows)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Documents", len(df))
        c2.metric("Success", int((df["processing_status"] == "SUCCESS").sum()))
        c3.metric("Escalated", int((df["escalation_required"] == "Yes").sum()))
        c4.metric("Not complaints", int((df["is_complaint"] == "No").sum()))
        f1, f2 = st.columns(2)
        cats = f1.multiselect("Category", sorted(df["complaint_category"].unique()))
        stats = f2.multiselect("Case status", sorted(df["case_status"].unique()))
        view = df
        if cats:
            view = view[view["complaint_category"].isin(cats)]
        if stats:
            view = view[view["case_status"].isin(stats)]
        g1, g2 = st.columns(2)
        g1.bar_chart(view["complaint_category"].value_counts())
        g2.bar_chart(view["case_status"].value_counts())
        st.dataframe(view[["document_id", "customer_name", "complaint_category", "case_status",
                           "escalation_required", "processing_status"]], use_container_width=True, hide_index=True)
        st.download_button("Download final_report.csv", svc.report_path().read_bytes(), "final_report.csv", "text/csv")
        doc = st.selectbox("Inspect a case", [""] + list(view["document_id"]))
        if doc:
            files = svc.read_case_files(doc)
            st.code(files["structured"] or "(none)", language="json")
            st.text(files["email"] or "(no email for this document)")
            st.markdown(files["summary"] or "(no summary)")

with tab_perf:
    st.write("Scores `output/final_report.csv` against the synthetic ground truth that ships with the data.")
    try:
        ev = svc.evaluate()
    except FileNotFoundError as exc:
        st.info(str(exc))
    else:
        st.metric("Documents with every field correct", f"{ev.all_fields_accuracy:.1%}")
        st.bar_chart(pd.Series(ev.field_accuracy, name="accuracy"))
        st.caption("Caution: ground truth is synthetic and the offline mock was tuned on it, so this is a smoke "
                   "test, not real-world accuracy. Re-run with a real LLM for a meaningful number.")

with tab_about:
    st.markdown("""
**Pipeline:** ingest (txt/pdf/docx) → Task 1 structured extraction (Pydantic, validate-and-retry)
→ Task 2 customer email + Task 3 internal summary (run in parallel) → files + `final_report.csv`.

Interfaces: CLI (`main.py`), REST API (FastAPI), this Streamlit app, and a Gradio app - all share one service layer.
""")
