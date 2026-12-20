# Accessible Places API

**[Try it live](https://accessible-places-api.fly.dev/docs)**: read the documentation and send requests from your browser.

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
| `PATCH /places/{id}` | Change some of its details (only the user who added it, or an admin) |
| `DELETE /places/{id}` | Delete a place and its reports (only the user who added it, or an admin) |
| `PUT /places/{id}/reports/{feature}` | Say whether a place has a feature: `yes`, `no` or `broken` (needs a login) |
| `GET /health` | Check that the app can reach its database |
| `GET /live` | Check that the app is running, without using the database |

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

## Deploy it

The database can be any PostgreSQL, such as [Neon](https://neon.com). Use its direct address, not the
pooled one. Create a new signing key with `openssl rand -hex 32`, and don't reuse the one in your
`.env`.

Each deployment runs `release.sh` first, which updates the tables. If that fails, the old version
keeps running.

### On Railway

[Railway](https://railway.com)'s free plan needs no payment card. The app sleeps when nobody uses it,
so the first request after a quiet spell is slow. Create a service from this repository, which uses
the `Dockerfile`, then set these in its settings:

| Setting | Value |
| --- | --- |
| Pre-deploy command | `sh release.sh` |
| Healthcheck path | `/live` |
| Variables | `DATABASE_URL`, `JWT_SECRET` and `CLIENT_IP_HEADER=X-Real-IP` |

There is no `railway.toml`, because Railway stops reading it on 2027-01-01. Its replacement is
written in TypeScript, which isn't worth adding for two settings.

### On Fly.io

`fly.toml` has the settings. [Fly.io](https://fly.io) needs a payment card: without one, it stops the
server every 5 minutes, and the free credit ends after 7 days.

```bash
fly apps create accessible-places-api   # if the name is taken, pick another and edit fly.toml
fly secrets import --stage              # paste the two lines below, then press Ctrl+D
fly deploy --ha=false                   # one server; without this, Fly.io starts two
```

```
DATABASE_URL=postgresql://...
JWT_SECRET=...
```

### Visitor addresses

Behind a proxy, every request seems to come from the proxy, so everyone would
share one rate limit. `CLIENT_IP_HEADER` names the header that holds the real address. Only use one
that the proxy always replaces, or visitors could fake it.

## Admins

Admins can change and delete any place. They can't be made through the API, only with this command,
for someone who has already registered:

```bash
docker compose exec api python -m app.admin grant ann@example.com               # on your computer
fly ssh console -C "python -m app.admin grant ann@example.com"                  # on Fly.io
```

Use `revoke` to undo it, which takes effect at once. Emails aren't confirmed, so make sure that the
account really belongs to the person.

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
