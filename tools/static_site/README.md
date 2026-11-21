# BeadMatch static export

This directory is a one-way publishing pipeline. It snapshots the current
FastAPI application into static HTML and JSON without changing the main
runtime.

```powershell
# GitHub Pages project path
python -m tools.static_site.build --out _site --base-path /BeadMatch

# Local preview at http://127.0.0.1:8090/
python -m tools.static_site.build --out _site --base-path ""
python -m http.server 8090 --directory _site
```

## Output

- Pre-rendered plaza, game, extra-activity, history, stars, and difficulty pages
- Per-game level and puzzle indexes
- One JSON file per public puzzle
- A browser-side API adapter at `static/static-api.js`

The adapter replaces public API calls with static data. History, stars, and
hidden difficulty settings are stored in browser `localStorage`; the server's
SQLite database and local configuration are never exported.

## Safety

The exporter refuses to replace an existing directory unless it contains the
`.beadmatch-static` marker. Generated output is disposable and should not be
committed.
