# sellops-backend

Multi-tenant inventory, order and delivery management API. FastAPI, SQLModel, PostgreSQL.

## Run locally

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r req.txt
cp .env.example .env              # fill in the password, JWT_SECRET and superadmin
python -m scripts.create_db       # creates the database if missing
alembic upgrade head
python -m scripts.seed            # creates the platform superadmin
python app.py                     # http://localhost:8000/docs
```

Or with Docker: `docker compose up --build`, then `docker compose exec backend python -m scripts.seed`.

## Test

```bash
pytest
```

Uses the Postgres server from `.env` with a separate `sellops_test` database, which is wiped on every run. Set `TEST_DATABASE_URL` to use another one (its name must end in `_test`).

## Layout

```
core/       config, database, base model, soft delete, security, pagination
modules/    business logic and tables, one folder per feature (not versioned)
api/v1/     routes and request/response schemas
```

## Auth and permissions

1. The superadmin creates an organization (`POST /api/v1/organizations`) with its first Owner.
2. Users log in with email or phone (`POST /api/v1/auth/login`).
3. `GET /api/v1/auth/me` returns the user's permission codes; the frontend shows menus and buttons from that list.
4. Protect an endpoint with `Depends(require_permission("order.create"))`.

Rows are never deleted. Every table has `deleted_at`; query with `select_active(Model)`.

## Adding a feature

1. `modules/<name>/`: `models.py`, `crud.py`, `permissions.py`
2. `api/v1/<name>/`: `route.py`, `schema.py`
3. Register the model in `modules/models.py`, the permissions in `modules/role/catalogue.py`, the router in `api/v1/router.py`
4. `alembic revision --autogenerate -m "add <name>"`, then `alembic upgrade head`

Always filter by `current_user.organization_id`.
