# SLEDGE Backend

FastAPI backend for **SLEDGE** (Travis County, Texas property tax protest builder). Pulls live property details and comparable sales with Tavily, computes valuation and savings deterministically in Python, verifies every sourced figure against its source with Claude, and drafts a Texas Tax Code Sec. 41.41 / 41.43(b)(3) protest letter.

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and add ANTHROPIC_API_KEY and TAVILY_API_KEY
```

## Run Server

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## Endpoints

- `GET /health` -> `{"ok": true}`
- `POST /api/sledge` -> streams `application/x-ndjson` events (`progress`, `result`, `error`)

### Quick Checks

Health check:
```bash
curl http://localhost:8000/health
```

Demo mode (no API calls):
```bash
curl -N -X POST http://localhost:8000/api/sledge \
  -H "Content-Type: application/json" \
  -d '{"address":"","demo":"1"}'
```

Live pipeline:
```bash
curl -N -X POST http://localhost:8000/api/sledge \
  -H "Content-Type: application/json" \
  -d '{"address":"2104 Barton Hills Dr, Austin, TX 78704"}'
```

## Caching Live Demo Data

```bash
cd backend
source .venv/bin/activate
python cache.py "2104 Barton Hills Dr, Austin, TX 78704" --slot 1
python cache.py "5608 Berkman Dr, Austin, TX 78723" --slot 2
```

## Tests

```bash
cd backend
source .venv/bin/activate
pytest -q
```
