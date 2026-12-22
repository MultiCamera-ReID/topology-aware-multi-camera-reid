FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir "streamlit==1.68.0" "httpx==0.28.1" "pydantic==2.14.4" "pillow==13.0.0"

COPY app/api ./app/api
COPY app/ui ./app/ui

EXPOSE 8501

CMD ["python", "-m", "streamlit", "run", "app/ui/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
