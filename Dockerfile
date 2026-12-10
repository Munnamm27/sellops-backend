FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY req.txt .
RUN pip install --no-cache-dir -r req.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "python -m scripts.create_db && alembic upgrade head && uvicorn app:app --host 0.0.0.0 --port 8000"]
