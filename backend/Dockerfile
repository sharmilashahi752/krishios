FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements*.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements-ai.txt --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements-prod.txt -c constraints.txt
COPY . .
RUN DJANGO_DEBUG=true python manage.py collectstatic --noinput \
 && useradd --create-home krishi && mkdir -p media && chown krishi media
USER krishi
# Threads, because most of the waiting is for Gemini and the weather service.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "8", "--timeout", "120"]
