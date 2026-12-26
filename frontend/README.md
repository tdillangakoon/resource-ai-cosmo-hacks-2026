# RE:SOURCE frontend

React 19 + Vite + TypeScript, Tailwind CSS 4, React Router, TanStack Query, react-i18next (English, Sinhala, Tamil),
Leaflet + OpenStreetMap, Recharts.

## Run it

```bash
# 1. the API (see the root README), listening on http://localhost:8000
cd frontend
npm install
npm run dev                  # http://localhost:5173, /api is proxied to the backend, so no CORS setup
```

`VITE_DEV_BACKEND` points the dev proxy somewhere else. In production set `VITE_API_URL` (see `.env.example`).

## Scripts

| Command | What it does |
|---|---|
| `npm run typecheck` | strict TypeScript |
| `npm test` | 41 unit and component tests (add `CONTRACT_API_URL=http://localhost:8000` to also run the real-API contract test) |
| `npm run build` | typecheck, then the production bundle in `dist/` |
| `npm run gen:api` | regenerate `src/api/schema.d.ts` from `../docs/openapi.json` after the backend changes |
| `npm run e2e` | Playwright, drives the real UI (see below) |

## End-to-end tests

```bash
# API running on :8000 with sample data (python -m scripts.seed_demo), then:
npm run build && npx vite preview --port 4173 &
npx playwright install chromium     # once
npm run e2e                         # 15 tests; screenshots go to e2e/screenshots/ (or $E2E_SHOTS)
```

Start the API with `RATE_LIMIT_ENABLED=false` for test runs (the tests register many accounts).
If Playwright cannot download a browser on your network, set `CHROMIUM_PATH` to any Chromium/Chrome binary.

## How it is organised

```
src/api/        typed client (token refresh, error mapping) and types generated from the OpenAPI file
src/auth/       login state; tokens live in localStorage, everything else is fetched
src/pages/      one file per screen; src/components/ shared pieces; src/lib/ helpers
src/i18n/       the three language files and setup (tests keep the keys identical)
e2e/            Playwright specs
```

Conventions worth keeping:
- **Every visible string goes through `t("...")`.** Add the key to all three files; `npm test` fails if one is missing or a placeholder differs.
- **Data fetching uses TanStack Query**, with query keys like `["listings", ...]`, `["exchanges", role]`; mutations invalidate them.
- **Errors go through `errorMessage(e, t)`** so rate limits, network failures and server messages read consistently.
- **Privacy rules live in the API, the UI only reflects them.** Do not try to hide data in the UI that the API returns.
- Tokens in `localStorage` are readable by any script on the page, so never render user text as HTML (React escapes by default; do not use `dangerouslySetInnerHTML`).

## Known limits

- Sinhala and Tamil strings are first drafts and need review by native speakers.
- Map tiles and place search use OpenStreetMap's public servers: fine for a demo, not for heavy traffic.
- Server error messages (409/422 details) are English only.
- No automated accessibility audit has been run; keyboard focus and labels were built in, but have not been tested with a screen reader.
