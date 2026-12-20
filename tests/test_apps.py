"""Tests for the service layer, REST API, Ollama provider and web apps (skipped if optional deps are missing)."""

import dataclasses
import json
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from complaint_processor.config import Settings
from complaint_processor.exceptions import FileTooLargeError, UnsupportedFormatError
from complaint_processor.service import ComplaintService

TEXT = "Hi, I am Priya Nair (priya@example.com). I was charged twice for my order and want a refund. Please help."


@pytest.fixture()
def svc(tmp_path):
    settings = dataclasses.replace(Settings.from_env(), output_dir=tmp_path / "out", provider="mock", api_token="")
    return ComplaintService(settings)


def test_service_process_text(svc):
    result = svc.process_text(TEXT)
    assert result.status == "SUCCESS" and result.extraction.email == "priya@example.com"


def test_service_rejects_bad_uploads(svc):
    with pytest.raises(UnsupportedFormatError):
        svc.process_upload("x.csv", b"hello world hello")
    svc.settings = dataclasses.replace(svc.settings, max_upload_mb=0)
    with pytest.raises(FileTooLargeError):
        svc.process_upload("x.txt", b"hello world")


def test_service_blocks_path_traversal(svc):
    with pytest.raises(ValueError):
        svc.read_case_files("../../etc/passwd")


def test_api_endpoints(svc):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    pytest.importorskip("multipart")
    from fastapi.testclient import TestClient

    from complaint_processor.api import create_app

    client = TestClient(create_app(svc))
    assert client.get("/health").json()["offline_mock"] is True
    assert client.post("/api/v1/process-text", json={"text": TEXT}).json()["status"] == "SUCCESS"
    ok = client.post("/api/v1/process-file", files={"file": ("c.txt", TEXT.encode())})
    assert ok.status_code == 200
    assert client.post("/api/v1/process-file", files={"file": ("c.csv", b"abc")}).status_code == 415
    assert client.post("/api/v1/process-text", json={"text": "short"}).status_code == 422
    assert client.get("/api/v1/report").status_code == 404  # nothing batched into the temp output yet
    assert client.get("/api/v1/cases/..%2Fsecret").status_code in (400, 404)


def test_api_key_enforced(svc):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from complaint_processor.api import create_app

    svc.settings = dataclasses.replace(svc.settings, api_token="s3cret")
    client = TestClient(create_app(svc))
    assert client.get("/health").status_code == 200
    assert client.post("/api/v1/process-text", json={"text": TEXT}).status_code == 401
    assert client.post("/api/v1/process-text", json={"text": TEXT}, headers={"X-API-Key": "s3cret"}).status_code == 200


def test_ollama_client_against_fake_server():
    from complaint_processor.llm.ollama_client import OllamaClient

    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            payload = json.dumps({"message": {"content": '{"ok": true}'}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = OllamaClient(f"http://127.0.0.1:{server.server_port}", "llama3.2")
        out = client.complete(task="t", system="sys", user="user", json_mode=True)
    finally:
        server.shutdown()
    assert json.loads(out) == {"ok": True}
    assert seen["path"] == "/api/chat" and seen["body"]["format"] == "json"


def test_gradio_process_function():
    pytest.importorskip("gradio")
    import gradio_app

    status, data, email, summary = gradio_app.process(None, TEXT)
    assert status.startswith("SUCCESS") and "Billing" in data


def test_streamlit_app_runs():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "streamlit_app.py"), default_timeout=30).run()
    assert not at.exception
