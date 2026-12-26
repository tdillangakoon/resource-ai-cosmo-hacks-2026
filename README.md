# RE:SOURCE

Your waste, someone's resource, inside communities you trust. A community-moderated reuse platform with
AI-assisted listing, meaning-based search and explainable, distance-aware ranking. Built for Cosmo Hacks 2026.

**Where are we?** See [`docs/PROGRESS.md`](docs/PROGRESS.md). Backend, database, AI/ML and the React frontend are built
and tested; deployment, real-key AI checks and the submission work are still to do.

## Run it locally

```bash
docker compose up -d                      # Postgres 16 + pgvector
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                      # set JWT_SECRET; the rest is optional
alembic upgrade head                      # all tables, pgvector extension, the default open community
uvicorn app.main:app --reload             # API on :8000, interactive docs on :8000/docs
```

No keys are needed to try everything except the AI parts. Without `GEMINI_API_KEY`, search answers in
`"mode": "keyword"` and photo-to-listing returns the manual form. Without Cloudinary keys, images are stored on local
disk (development only).

Handy commands (run from `backend/`):

```bash
python -m scripts.seed_demo               # 34 clearly-labelled sample listings
python -m scripts.make_admin you@x.com    # make the first platform admin (register in the app first)
python -m scripts.backfill_embeddings     # needs GEMINI_API_KEY: embed anything still missing
python -m scripts.smoke_test http://localhost:8000   # the whole Gate 1 flow over real HTTP (also works on the deployed URL)
python -m scripts.export_openapi          # refresh docs/openapi.json and docs/API_ENDPOINTS.md
```

## Tests (CI runs the same)

```bash
cd backend
ruff check . && ruff format --check .
pytest -q                                 # SQLite: fast; Postgres-only tests are skipped

# The full suite (hybrid search, real-thread reservation race, ...) needs Postgres:
docker compose exec db psql -U resource -c "CREATE DATABASE resource_test"
TEST_DATABASE_URL=postgresql+psycopg://resource:resource@localhost:5432/resource_test pytest -q
```

## Frontend

```bash
cd frontend && npm install
npm run dev          # http://localhost:5173 (talks to the API on :8000 through a proxy)
npm test             # 41 tests;  npm run e2e  runs the real UI in a browser (see frontend/README.md)
```

## AI and ML

```bash
cd ml && pip install -r requirements.txt
python evaluate.py     # search quality: keyword vs semantic vs hybrid (set GEMINI_API_KEY for the semantic rows)
python simulate.py     # static vs adaptive ranking on a labelled synthetic simulator -> ml/results/
```

Read [`docs/LEARNING.md`](docs/LEARNING.md) before talking about adaptive ranking: in our simulation it did not beat
the static ranking, and the code is switched off by default.

## Layout

- `backend/app/<module>/`: auth, users, communities, listings, exchanges, search, ai, wanted, notifications, moderation, impact, learning. Each router is registered in `app/main.py`.
- `backend/alembic/versions/`: migrations. Change `app/db/models.py`, run `alembic revision --autogenerate -m "..."`, **read the generated file**, then `alembic upgrade head`.
- `frontend/`: the React app (see `frontend/README.md`). `src/i18n/` has English, Sinhala and Tamil strings.
- `ml/`: sample data, labelled queries, evaluation and simulation. `docs/`: API notes, progress, security review, AI usage log.

## Deploy

1. **Neon:** create a database, enable nothing by hand (the first migration enables pgvector). Copy the connection string.
2. **Render:** New > Blueprint > this repo (uses `render.yaml`). Fill in `DATABASE_URL`, `FRONTEND_ORIGIN`, `PUBLIC_BASE_URL`, `GEMINI_API_KEY` and the three `CLOUDINARY_*` values. The start command runs migrations automatically.
3. **Vercel:** import the repo, set the *Root Directory* to `frontend` (framework Vite is detected), and add the environment variable `VITE_API_URL` = your Render URL (no trailing slash). `vercel.json` already makes deep links work. Then put the Vercel URL into Render's `FRONTEND_ORIGIN` (comma-separate it with any preview URL) and redeploy the API, otherwise the browser blocks the calls.
4. **Check it:** `python -m scripts.smoke_test https://<your-render-url>` (the first call can take a minute while the free tier wakes up).
5. **Keep it warm for the demo:** set the repository variable `API_URL`; `.github/workflows/keepalive.yml` pings `/health` every 10 minutes. Turn it off afterwards.
6. Make yourself admin: run `python -m scripts.make_admin you@x.com` with `DATABASE_URL` pointing at Neon.
