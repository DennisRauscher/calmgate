FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY policy.yaml ./policy.yaml
COPY n8n ./n8n

RUN mkdir -p /app/data

EXPOSE 3080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3080"]
