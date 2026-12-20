# AI Customer Complaint & Case Processing System

A batch-oriented GenAI workflow that reads customer complaint documents (`.txt`, `.pdf`, `.docx`) from a `data/` folder and, for every document, runs three AI tasks: **structured extraction**, a **customer response email** and an **internal case summary**. Results are written to `output/` together with a consolidated `final_report.csv`.

Built for the *GenAI Development Program - Final Evaluation, Project 1 (AI-Powered Document Processing & Business Workflow)*.

---

## 1. Problem statement

Customer-care teams receive complaints as unstructured documents in many formats. Reading each one, copying the details into a tracker, writing a reply and briefing a manager is slow and inconsistent. The goal is to automate that routine while keeping the output **structured, validated and grounded in the source document** (no invented facts).

## 2. Solution overview

For every file in `data/` the system:

1. **Ingests** the file and extracts clean text (handles unsupported, empty, corrupt and oversized files).
2. **Task 1 - Structured extraction:** the LLM returns JSON that is validated against a Pydantic schema (`CaseExtraction`). Invalid output is sent back to the model with the exact validation error (up to 3 attempts); the raw LLM text is never saved directly.
3. **Task 2 - Customer email** and **Task 3 - Internal case summary** run **in parallel**, both grounded on the extracted data plus the source text.
4. **Writes** per-document files and a consolidated CSV report.

Several documents are processed concurrently (thread pool), so this is parallel at two levels: across documents and across Tasks 2/3 within a document.

## 3. Architecture

![Architecture](docs/architecture.png)

```
data/ ─► Batch runner ─► Ingestion ─► Task 1: Extraction (Pydantic) ─┬─► Task 2: Customer email ─┐
         (thread pool)   (txt/pdf/docx)                              └─► Task 3: Case summary  ──┤
                                                                                                  ▼
                         LLM layer: OpenAI | Gemini | offline mock              output/ + final_report.csv
```

## 4. Technology stack

| Area | Choice |
|---|---|
| Language | Python 3.10+ |
| Structured output | Pydantic v2 (schema, enums, validators) + LLM JSON mode |
| LLM providers | OpenAI (`gpt-4o-mini`), Google Gemini (`gemini-2.0-flash`), local **Ollama** (`llama3.2`), or built-in offline mock |
| Apps / deployment | **FastAPI** REST API, **Streamlit** app, **Gradio** app, Docker + docker-compose |
| Document parsing | `pypdf`, `python-docx`, plain text |
| Concurrency | `concurrent.futures.ThreadPoolExecutor` |
| Config | environment variables / `.env` via `python-dotenv` |
| Testing | `pytest` (30 tests, no API key needed) |
| Logging | Python `logging` to console and `output/logs/processing.log` |

## 5. Project structure

```
complaint-case-processor/
├── main.py                       # CLI entry point
├── streamlit_app.py, gradio_app.py   # web apps
├── Dockerfile, docker-compose.yml, requirements-app.txt
├── complaint_processor/
│   ├── config.py                 # Settings from env / .env (no hard-coded values)
│   ├── models.py                 # Pydantic schemas: CaseExtraction, CustomerEmail, CaseSummary, ProcessingResult
│   ├── ingestion.py              # file discovery + txt/pdf/docx text extraction
│   ├── prompts.py                # all prompt templates
│   ├── tasks.py                  # 3 AI tasks + validate-and-retry loop + email guardrail
│   ├── workflow.py               # per-document orchestration (sequential + parallel)
│   ├── batch.py                  # batch runner over data/
│   ├── reporting.py              # per-document files + final_report.csv
│   ├── service.py, api.py, evaluation.py   # shared service layer, FastAPI app, accuracy scoring
│   ├── exceptions.py, logging_setup.py
│   └── llm/                      # base (retry/backoff), openai_client, gemini_client, mock_client, ollama_client
├── data/                         # 1,000 fictional complaint documents (txt, pdf, docx) - default input
├── output/                       # results for all 1,000 documents + evaluation.txt
├── data_ground_truth.csv         # correct answers for the 1,000 documents (used by evaluate.py)
├── tests/                        # test_pipeline.py, test_apps.py
├── scripts/                      # generate_bulk_data.py (creates data/ + ground truth), evaluate.py (scoring)
├── docs/                         # architecture.png, DEPLOYMENT.md, screenshots/, PPT
├── scripts/windows/              # .bat launchers
├── requirements.txt, .env.example, .gitignore
```

## 6. Setup

```bash
git clone <your-repo-url>
cd complaint-case-processor
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

### Environment variables (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `openai`, `gemini`, `ollama`, `mock` or `auto` (OpenAI key → Gemini key → mock; never auto-picks ollama) |
| `OLLAMA_HOST` / `OLLAMA_MODEL` | `http://localhost:11434` / `llama3.2` | Local Ollama server and model |
| `MAX_UPLOAD_MB` | `5` | Largest file accepted by the API / web apps |
| `API_TOKEN` | empty | If set, the REST API requires it in an `X-API-Key` header |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | - / `gpt-4o-mini` | OpenAI credentials and model |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | - / `gemini-2.0-flash` | Gemini credentials and model |
| `DATA_DIR` / `OUTPUT_DIR` | `data` / `output` | Input and output folders |
| `MAX_WORKERS` | `4` | Documents processed in parallel |
| `MAX_RETRIES` | `3` | API retries with exponential backoff |
| `MAX_DOCUMENT_CHARS` | `20000` | Longer documents are truncated |
| `COMPANY_NAME` | `Acme Customer Care` | Used in the email sign-off |
| `LOG_LEVEL` | `INFO` | Logging level |

**No API key?** Leave everything empty - the app uses the built-in **offline mock provider** (rule-based, not a real LLM) so the full pipeline can still be run and evaluated. For real LLM output add an OpenAI or Gemini key.

## 7. How to run

```bash
python main.py                         # processes the 1,000 files in data/ (provider from .env)
python main.py --provider mock         # force offline mode
python main.py --provider openai --workers 2
python main.py --data-dir my_docs --output-dir my_results
python -m pytest -q                    # run the tests
python scripts/generate_bulk_data.py --count 1000 --out data --seed 42   # regenerate data/ + ground truth
python scripts/evaluate.py             # score output/final_report.csv against data_ground_truth.csv
```

Exit code: `0` all OK, `1` at least one document failed, `2` nothing could be processed / configuration error.

## 7b. Apps and deployment (FastAPI, Streamlit, Gradio, Docker)

The CLI, REST API and both web apps share one service layer (`complaint_processor/service.py`).

```bash
pip install -r requirements-app.txt                 # base requirements + FastAPI, Streamlit, Gradio
uvicorn complaint_processor.api:app --port 8000     # REST API, Swagger UI at http://localhost:8000/docs
streamlit run streamlit_app.py                      # http://localhost:8501
python gradio_app.py                                # http://localhost:7860
docker compose up --build                           # all three in containers
```

Windows users can double-click the launchers in `scripts\windows\` (`setup.bat`, `run_api.bat`, `run_streamlit.bat`, `run_gradio.bat`, `run_cli.bat`, `run_tests.bat`).
Full instructions for Docker, Streamlit Community Cloud, Hugging Face Spaces and Render are in [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Real screenshots of the running apps are in `docs/screenshots/`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness + active provider |
| `POST /api/v1/process-text` | JSON `{"text": "..."}` → extraction, email, summary |
| `POST /api/v1/process-file` | Multipart upload of .txt/.pdf/.docx (415 / 413 / 422 on bad input) |
| `POST /api/v1/batch/run` | Process the whole `data/` folder (409 if already running) |
| `GET /api/v1/report`, `/cases/{id}`, `/evaluation` | Browse results and the accuracy score |

## 7c. Course technology coverage

Course brochure tools vs. this project (honest mapping - Project 1 does not need every tool):

| Course tool | Status here |
|---|---|
| OpenAI, Gemini | Used - real provider clients (not exercised in this repo's test runs; no keys) |
| Ollama (local LLM) | Used - `LLM_PROVIDER=ollama` (tested against a fake local server only) |
| FastAPI, Streamlit, Gradio | Used - `api.py`, `streamlit_app.py`, `gradio_app.py` (run and screenshotted with the offline mock) |
| Docker / Git / GitHub | Dockerfile + compose included (build not tested in the authoring environment); `.gitignore` keeps secrets out |
| Claude, Mistral, HuggingFace, Transformers, vLLM, LM Studio | Not used. The provider interface (`llm/base.py`) lets any of them be added; vLLM and LM Studio expose OpenAI-compatible servers |
| LangChain, LangGraph, LangSmith, CrewAI, Chroma | Not used - the brief's Project 1 asks for a plain sequential/parallel workflow; no retrieval or agents are needed |
| n8n, Replit, Cursor, Copilot, Windsurf | Development/automation tools, not project components |

## 8. Sample input

`data/complaint_0412.txt` (one of the 1,000 input files; the set mixes form-style and free-text emails, txt/pdf/docx, complaints and non-complaint feedback):

```
CUSTOMER COMPLAINT FORM
Date: 2026-08-16
Customer Name: Ethan Reddy
Email: ethan.reddy412@example.com
Phone: (975) 555-7557
Product/Service: Electric Kettle K2
Issue: The product is damaged and the motor makes a burning smell.
Resolution: None yet.
Escalation: Escalated to Senior Support Manager.
Supporting Information: No supporting documents attached.
```

## 9. Sample output for that document

`output/structured_data/complaint_0412.json`

```json
{
  "customer_name": "Ethan Reddy",
  "email": "ethan.reddy412@example.com",
  "phone": "(975) 555-7557",
  "complaint_category": "Product Defect",
  "issue_description": "The product is damaged and the motor makes a burning smell.",
  "resolution_provided": null,
  "is_complaint": true,
  "escalation_required": true,
  "supporting_document_available": false,
  "case_status": "Escalated"
}
```

`output/customer_emails/complaint_0412.txt`

```
Subject: Update on your product defect complaint

Dear Ethan Reddy,

Thank you for contacting us and for bringing this matter to our attention. We are sorry for the inconvenience you experienced.

Our records show that your concern relates to: The product is damaged and the motor makes a burning smell.

We have not yet recorded a resolution, and our team is reviewing your case.
Your case has been escalated to a senior team member for further attention.
The current status of your case is: Escalated.

If you have any further questions, please reply to this email.

Kind regards,
Customer Care Team
Acme Customer Care
```

`output/case_summaries/complaint_0412.md`

```
# Case Summary - complaint_0412

**Source document:** complaint_0412.txt

## Case overview
Ethan Reddy raised a product defect complaint.

## Key issue
The product is damaged and the motor makes a burning smell.

## Action taken
No action recorded in the source document.

## Current status
Escalated

## Recommended next action
Follow up with the escalation owner and update the customer.
```

`output/final_report.csv` has one row per document (1,000 rows). One example per category:

| document_id | customer_name | complaint_category | is_complaint | escalation_required | case_status |
|---|---|---|---|---|---|
| complaint_0001 | Arjun Sharma | Refund | Yes | No | Open |
| complaint_0002 | Olivia Singh | Technical Issue | Yes | Yes | Escalated |
| complaint_0003 | Pooja Mehta | Service Quality | Yes | No | Resolved |
| complaint_0004 | Sanjay Menon | Product Defect | Yes | No | Resolved |
| complaint_0010 | Daniel Taylor | Billing | Yes | No | Resolved |
| complaint_0019 | Pooja Rao | Delivery | Yes | No | Open |
| feedback_0011 | Rahul Gupta | Other | No | No | No Action Required |

> The committed output was produced with the offline mock provider so it is reproducible. Real OpenAI/Gemini output will be more natural in tone and better at unusual documents.

## 9b. Scale test: 1,000 documents

```bash
# already done and included in this repo; commands to reproduce:
python scripts/generate_bulk_data.py --count 1000 --out data --seed 42   # fictional documents + data_ground_truth.csv
python main.py --provider mock --workers 8                                # reads data/, writes output/
python scripts/evaluate.py output/final_report.csv data_ground_truth.csv
```

| Measure | Result (offline provider) |
|---|---|
| Documents | 1,000 (391 txt, 297 pdf, 312 docx) |
| Processed successfully | 1,000 (0 partial, 0 failed) |
| Outputs | 1,000 JSON + 1,000 summaries + 921 emails (non-complaints get none) |
| Wall-clock time | about 6-7 seconds, 8 workers |

**Read the accuracy with care.** The documents are synthetic and were written from templates by the same author as the offline extractor, which was then tuned on them, so the 100% field accuracy it scores is optimistic and says little about real-world complaints. A first untuned run scored 65% of documents fully correct; fixing the extractor bugs it exposed (sign-off words counted as praise, negated resolutions, "None" attachments) raised that. Real LLM runs on real documents should be re-scored with `evaluate.py` against hand-labelled data. A real LLM provider will take much longer than the offline run (about three API calls per complaint) and may hit rate limits; lower `--workers` if so.

## 10. Key design decisions

- **Extract once, generate twice.** Tasks 2 and 3 use the validated Task 1 result as grounding, which reduces hallucination and makes the workflow genuinely multi-step rather than one big prompt.
- **Pydantic as the contract.** Enums for category/status, email format validation, `Yes/No` → bool coercion, and `"N/A"`/`"None"` → `null`.
- **Validate-and-retry with error feedback.** On invalid JSON or schema violations the model is re-asked with the exact error.
- **Hallucination guardrail on emails.** Emails containing unfilled placeholders (`[Name]`) or email addresses not present in the source are rejected and regenerated. Prompts explicitly forbid inventing amounts, dates, refund timelines or staff names.
- **Prompt-injection awareness.** Document text is wrapped in `<document>` tags and the system prompt marks it as untrusted data.
- **Isolation of failures.** One bad file never stops the batch; a failure in the email or summary task gives status `PARTIAL` while keeping the other results.
- **Provider abstraction.** OpenAI, Gemini and the mock share one interface, so the workflow code does not change when the provider does.
- **Fresh outputs each run.** Previous results are cleared so stale files never mix with new ones.

## 11. Limitations

- Scanned/image-only PDFs have no text layer (no OCR) and are reported as failed with a clear message.
- Long documents are truncated to `MAX_DOCUMENT_CHARS` (20,000 characters by default).
- The offline mock provider is rule-based; it is a demo/testing stand-in, not an LLM, and handles only documents similar to the samples well.
- Generated emails are drafts - they are not sent and should be reviewed by a human before sending.
- The system does not de-duplicate repeated complaints from the same customer and has no database or web UI.
- Reports contain personal data (names, emails, phones); handle the `output/` folder accordingly. The sample data is entirely fictional.
