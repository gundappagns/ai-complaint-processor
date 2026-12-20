"""Gradio app for the complaint processing workflow (also suits Hugging Face Spaces).

Run:  python gradio_app.py        -> http://localhost:7860
"""

from __future__ import annotations

import json
import os

import gradio as gr

from complaint_processor.exceptions import ProcessingError
from complaint_processor.service import ComplaintService

svc = ComplaintService()
HEADERS = ["document_id", "customer_name", "complaint_category", "case_status",
           "escalation_required", "processing_status"]


def _format(result):
    status = f"{result.status}  ({result.duration_seconds:.2f}s)"
    if result.errors:
        status += "\n" + "\n".join(result.errors)
    data = json.dumps(result.extraction.model_dump(mode="json"), indent=2) if result.extraction else ""
    email = f"Subject: {result.email.subject}\n\n{result.email.body}" if result.email else \
        "(no customer email - not a complaint or generation failed)"
    s = result.summary
    summary = (f"**Overview:** {s.case_overview}\n\n**Key issue:** {s.key_issue}\n\n**Action taken:** {s.action_taken}\n\n"
               f"**Current status:** {s.current_status}\n\n**Next action:** {s.recommended_next_action}") if s else ""
    return status, data, email, summary


def process(file_path, text):
    try:
        if file_path:
            with open(file_path, "rb") as handle:
                result = svc.process_upload(os.path.basename(file_path), handle.read())
        elif text and text.strip():
            result = svc.process_text(text)
        else:
            return "Upload a file or paste text first.", "", "", ""
    except ProcessingError as exc:
        return f"Error: {exc}", "", "", ""
    return _format(result)


def batch_table(category="All"):
    rows = svc.load_report()
    if category != "All":
        rows = [r for r in rows if r["complaint_category"] == category]
    return [[r[h] for h in HEADERS] for r in rows[:500]]


def categories():
    return ["All"] + sorted({r["complaint_category"] for r in svc.load_report()})


with gr.Blocks(title="Complaint & Case Processor") as demo:
    gr.Markdown("# AI Customer Complaint & Case Processing\n"
                f"LLM provider: **{svc.provider}**" + ("  -  *offline rule-based mock, not a real LLM*" if svc.is_offline_mock else ""))
    with gr.Tab("Process a document"):
        with gr.Row():
            with gr.Column():
                file_in = gr.File(label="Upload .txt / .pdf / .docx", type="filepath", file_types=[".txt", ".pdf", ".docx"])
                text_in = gr.Textbox(label="...or paste complaint text", lines=8)
                go = gr.Button("Process", variant="primary")
            with gr.Column():
                status_out = gr.Textbox(label="Status", lines=2)
                json_out = gr.Code(label="Task 1 - Structured data", language="json")
        email_out = gr.Textbox(label="Task 2 - Customer email", lines=10)
        summary_out = gr.Markdown(label="Task 3 - Internal case summary")
        go.click(process, [file_in, text_in], [status_out, json_out, email_out, summary_out], api_name="process")
    with gr.Tab("Batch results"):
        cat = gr.Dropdown(categories(), value="All", label="Category")
        table = gr.Dataframe(value=batch_table(), headers=HEADERS, interactive=False)
        cat.change(batch_table, cat, table)
        gr.Button("Refresh").click(lambda: (gr.update(choices=categories()), batch_table()), None, [cat, table])

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))
