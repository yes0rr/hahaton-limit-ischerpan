# Site4Sites: образ приложения (Python HTTP-сервер + статический фронтенд)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# git нужен для истории версий сайтов, отката и подключения Git-репозиториев;
# libgomp1 нужен CTranslate2 (движок faster-whisper) для распознавания речи на CPU
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Каталоги данных создаются заранее, чтобы именованные тома Docker унаследовали права пользователя app
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /app/data /app/site_workspace /app/site_staging /app/site_projects \
    && chown -R app:app /app
USER app

EXPOSE 8001

ENV PORT=8001 \
    HOST=0.0.0.0 \
    ENABLE_DEMO_LOGIN=1

CMD ["python", "-u", "backend/server.py"]
