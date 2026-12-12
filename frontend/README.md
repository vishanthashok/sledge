# SLEDGE frontend

Run from `frontend/` with Node 20 or 22 and npm.

## Demo without a server

```sh
npm ci
NEXT_PUBLIC_USE_MOCK=1 npm run dev
```

Open http://localhost:3000. Demo house 1 plays 46 events in about 13 seconds, then shows the Brentwood case with a homestead warning. Demo house 2 shows a Berkman case where the available evidence does not support filing. Both chips always select War Room. Quick uses a five-step flow. Enter `error` to test retry and recovery.

All mock records, citations and quotes are illustrative. The first fixture also serves custom addresses in mock mode. Its summary time represents the simulated investigation, while the live timer measures playback time.

## Live mode

```sh
NEXT_PUBLIC_USE_MOCK=0 NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

The API must allow the frontend origin. Keep provider credentials on the server. The client posts JSON to `/api/sledge` and buffers NDJSON across network chunks. The default tax rate is omitted so the server can tag it ASSUMED. Entered rates are sent as fractions. Progress-only streams show the stepper. Agent events switch the view to the board and optional `war_room` data adds the verdict, evidence and challenges.

The board counts observed tool calls, tracks agents by phase and measures elapsed time. An optional event stats snapshot can supply cumulative calls and pages. Unreported pages display a dash. The report uses returned stats and only displays a percentage gap when supplied as `analysis.gap_percent`. Connectors use hunter names in attack detail and the rebutting agent on replies.

## Production

Set the public variables before building. Next.js embeds them at build time.

```sh
npm run build
npm start
```

Check both demos, Quick, retry, evidence tabs, source links, download and print preview. Only the document should appear in print. Preview captures under docs use a local component harness with substitute fonts, icons and reduced motion.

## Filing workflow

Use **Prepare filing packet** in the report to jump to the five-step filing desk. Confirm the property ID, enter the owner information, select a hearing preference and review the supporting evidence. The affidavit preference includes Form 50-283. Check the packet, calendar download and confirmation number with sample information before connecting a server.

Live mode expects `POST /api/packet` and `GET /api/packet/ics` on the same API origin. The packet endpoint can return JSON or a PDF. The calendar request uses address and optional deadline and property ID query fields. The wizard stores a confirmation number locally per property address. It does not submit a protest.

The mock packet is a one-page preview listing the simulated packet sections. The filing estimate uses the original filing fixture. The judge's range comes from the separate War Room verdict.
