# Deployment guide

Nothing here was deployed to a cloud from the authoring environment; local runs of the API, Streamlit and Gradio apps were verified, Docker/cloud steps are documented but untested.

## Secrets
Never commit `.env`. Locally: `copy .env.example .env` and edit. On hosts: use their secrets/environment settings.
No key? The app runs on the offline rule-based mock (not a real LLM).

## 1. Local
`pip install -r requirements-app.txt`, then run `uvicorn complaint_processor.api:app`, `streamlit run streamlit_app.py` or `python gradio_app.py` (Windows: `scripts\windows\*.bat`).

## 2. Docker
```bash
cp .env.example .env
docker compose up --build     # API :8000, Streamlit :8501, Gradio :7860
docker build -t complaint-app . && docker run -p 8000:8000 --env-file .env complaint-app
```
`data/` and `output/` are mounted as volumes. Set `API_TOKEN` before exposing the API publicly.

## 3. Streamlit Community Cloud
1. Push the repo to GitHub (without `.env`).
2. share.streamlit.io → New app → repo, branch, main file `streamlit_app.py`; set requirements file to `requirements-app.txt` (rename/copy to `requirements.txt` if the UI only reads that name).
3. Advanced settings → Secrets (TOML): `LLM_PROVIDER = "gemini"` and `GEMINI_API_KEY = "..."`.

## 4. Hugging Face Spaces (Gradio)
1. New Space → SDK Gradio. Upload the repo; the README needs front matter `app_file: gradio_app.py`.
2. Space Settings → Variables and secrets: add `LLM_PROVIDER`, `OPENAI_API_KEY` or `GEMINI_API_KEY` as secrets.
3. Spaces uses `requirements.txt`; add `gradio` there or copy `requirements-app.txt` over it.

## 5. FastAPI on Render / any VM
Build command `pip install -r requirements-app.txt`; start command `uvicorn complaint_processor.api:app --host 0.0.0.0 --port $PORT`; add env vars in the dashboard. Health check path `/health`.

## 6. Local LLM with Ollama
`ollama pull llama3.2`, `ollama serve`, then `LLM_PROVIDER=ollama` in `.env`. From Docker use `OLLAMA_HOST=http://host.docker.internal:11434`.
