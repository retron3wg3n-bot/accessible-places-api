# Accessible Places API

A REST API for finding places and reporting their accessibility features, such as step-free
entrances, braille signs and working elevators.

**Status:** early development. Only `GET /health` exists so far.

## Run it

You need Docker.

```bash
docker compose up --build
```

- Health check: http://localhost:8000/health
- API documentation: http://localhost:8000/docs

Stop it with Ctrl+C. The database is kept between runs; `docker compose down -v` deletes it.

## Run the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
docker compose up -d db
pytest
ruff check . && ruff format --check .
```

## Built with

Python, FastAPI, SQLAlchemy, PostgreSQL, Docker and GitHub Actions.
