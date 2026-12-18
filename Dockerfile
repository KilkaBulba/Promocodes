FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Сначала зависимости - чтобы слой кэшировался, пока requirements.txt не менялся
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 8000

# В docker-compose.yml эта команда переопределяется (там --reload для разработки)
CMD ["uvicorn", "app.infrastructure.main:app", "--host", "0.0.0.0", "--port", "8000"]


