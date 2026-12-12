# SLEDGE frontend

Next.js (App Router, TypeScript, Tailwind v4) UI for SLEDGE. Enter a Travis County address, watch the 5-step stepper, get a cited protest letter.

## Run

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000.

## Modes

| Variable | Default | Effect |
|---|---|---|
| `NEXT_PUBLIC_USE_MOCK` | unset | `1` plays `mocks/sample-result.json` with fake progress events. No backend needed. |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend base URL. The app POSTs to `{API_URL}/api/sledge`. |

Mock mode (demo-safe):

```bash
NEXT_PUBLIC_USE_MOCK=1 npm run dev
```

Live mode, backend on :8000:

```bash
NEXT_PUBLIC_USE_MOCK=0 npm run dev
```

Env vars are read at build/dev start. Restart the dev server after changing them. A "Mock data" chip shows in the header when mock mode is on.

In mock mode, type `error` as the address to see the error screen.

## Backend contract notes

- Request body: `{ address, notice?, tax_rate?, demo? }`. Empty notice fields are omitted.
- `tax_rate` is sent as a decimal (2.5% becomes `0.025`) and only when the user changes it from the 2.0% default. Otherwise the backend should apply its own assumed rate.
- Demo links send `{ address: "Demo house 1", demo: "1" }` (or `"2"`).
- Response is NDJSON (`progress`, `result`, `error`). The backend must allow CORS from the frontend origin.
- Tax rate display accepts `0.02` or `2` and shows `2%` either way.

## Layout

```
app/page.tsx            state machine: idle > running > done | error
lib/types.ts            API contract types
lib/api.ts              NDJSON streaming client + mock player
lib/format.ts           $, commas, % formatting only (no math on values)
components/             Hero, Stepper, SavingsCard, HomesteadBanner, SubjectCard,
                        CompTable, TagBadge, ProtestDoc, InfoCards, ErrorState, Footer
mocks/sample-result.json
```

Print / Save PDF prints only the protest letter (see `@media print` in `app/globals.css`).
