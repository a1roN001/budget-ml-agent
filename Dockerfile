FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONIOENCODING=utf-8

WORKDIR /app

# 1. Создаём non-root пользователя и нужные папки с правами для него
RUN adduser -u 5678 --disabled-password --gecos "" appuser && \
    mkdir -p /app/workspace /app/logs && \
    chown -R appuser:appuser /app

# 2. Устанавливаем зависимости от имени root (чтобы pip мог писать в системный Python)
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt

# 3. Копируем код проекта сразу с владельцем appuser
COPY --chown=appuser:appuser . .

# 4. Переключаемся на non-root пользователя только в самом конце
USER appuser

ENTRYPOINT ["python", "-m", "agent.main"]
CMD ["--chat"]
