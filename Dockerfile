FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-app.txt ./
RUN pip install --no-cache-dir -r requirements-app.txt
COPY . .
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8000 8501 7860
# Default: REST API. docker-compose overrides the command for the Streamlit and Gradio services.
CMD ["uvicorn", "complaint_processor.api:app", "--host", "0.0.0.0", "--port", "8000"]
