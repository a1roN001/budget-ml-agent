FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONIOENCODING=utf-8

WORKDIR /app

# Создаём non-root пользователя заранее
RUN adduser -u 5678 --disabled-password --gecos "" appuser

# Устанавливаем только production-зависимости без кэша pip
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt

# Копируем исходный код сразу с правами non-root пользователя
COPY --chown=appuser:appuser . .

USER appuser

# ENTRYPOINT позволяет передавать --prompt "Hello" при docker run
ENTRYPOINT ["python", "-m", "agent.main"]
CMD ["--chat"]