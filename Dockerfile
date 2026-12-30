FROM python:3.12

WORKDIR /app

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /app/db

COPY web_api.py .
COPY ai_client.py .
COPY chat_context.py .
COPY conversation.py .
COPY database.py .
COPY tool_config.py .
COPY tool_executor.py .
COPY static/ ./static/