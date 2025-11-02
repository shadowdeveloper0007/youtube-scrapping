# YouTube Scout — local UI

This small app serves a responsive frontend that shows videos discovered by `scout.py` (from `downloaded/candidates.json`) and also lets you run live searches using the same `search_yt` logic from `scout.py`.

How it works
- `app.py` is a tiny Flask server with:
  - `GET /api/candidates` → returns `downloaded/candidates.json`
  - `POST /api/search` → runs `scout.search_yt(query)` and returns results
  - `/` → serves the responsive UI

Run

1. Create/activate a virtualenv and install requirements:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Start the server:

```bash
python app.py
```

3. Open http://localhost:8000 in your browser.

Notes & security
- The search endpoint uses the same scraping logic in `scout.py` (requests to YouTube's internal API). Use responsibly and respect YouTube's terms.
- The server runs locally and is not hardened for production.

