# Accessible Places API

A REST API for finding places and reporting their accessibility features, such as step-free
entrances, braille signs and working elevators.

**Status:** early development. What works so far:

| Method and path | Purpose |
| --- | --- |
| `POST /auth/register` | Create an account |
| `POST /auth/login` | Get a token that lasts 30 minutes |
| `POST /places` | Add a place (needs a login) |
| `GET /places` | List places, with filters for `city`, `category` and `feature`, a page at a time |
| `GET /places/{id}` | Get one place, with the number of `yes`, `no` and `broken` reports for each feature |
| `PATCH /places/{id}` | Change some of its details (only the user who added it) |
| `PUT /places/{id}/reports/{feature}` | Say whether a place has a feature: `yes`, `no` or `broken` (needs a login) |
| `GET /health` | Check that the app can reach its database |

Too many attempts to log in or register get a 429, with a `Retry-After` header saying how many
seconds to wait.

## Run it

You need Docker. First, create a private key for signing login tokens:

```bash
echo "JWT_SECRET=$(openssl rand -hex 32)" > .env
```

Git ignores `.env`. Never share it: anyone who has the key can log in as anyone. Then start the API:

```bash
docker compose up --build
```

- Health check: http://localhost:8000/health
- API documentation: http://localhost:8000/docs

In another terminal, add the features and some made-up places:

```bash
docker compose exec api python -m app.seed --samples
```

Stop it with Ctrl+C. The database is kept between runs; `docker compose down -v` deletes it.

## Behind a proxy

The limits count attempts by IP address. Behind a hosting company's proxy, every request seems to
come from the proxy, so everyone would share one limit. Set `FORWARDED_ALLOW_IPS` to the proxy's
address, and uvicorn will use the real one. Don't set it to `*` unless the proxy replaces any
`X-Forwarded-For` header that callers send, or they could fake their address.

## Change the database

Edit `app/models.py`, then, with the database running and the virtual environment active:

```bash
alembic revision --autogenerate -m "Describe the change"
alembic upgrade head
```

Read the generated file in `migrations/versions/` before you run it. Autogenerate can miss changes:
it sees a renamed column as one dropped and one added, which would lose its data.

## Run the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
docker compose up -d db
pytest
ruff check . && ruff format --check .
```

The tests create their own database, `places_test`, so your development data is safe.

## Built with

Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Docker and GitHub Actions.
