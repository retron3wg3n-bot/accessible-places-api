FROM python:3.13-slim

WORKDIR /code
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .
COPY alembic.ini release.sh ./
COPY migrations ./migrations

# Don't run as root.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# Some hosting companies choose the port, and say which in PORT. exec makes uvicorn receive the
# signal to stop, so it can finish the requests it's working on.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
