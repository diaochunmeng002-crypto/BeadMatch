"""Build a GitHub Pages snapshot without changing the FastAPI application.

Usage:

    python -m tools.static_site.build --out _site --base-path /BeadMatch

The exporter imports the existing plaza app through FastAPI's TestClient,
snapshots its HTML and public puzzle APIs, and adds a browser-side API shim.
Server-side history, stars, and difficulty settings are never exported; the
static site stores those in browser storage instead.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = Path(__file__).resolve().parent / "runtime"
STATIC_API_JS = RUNTIME_DIR / "static-api.js"
MARKER = ".beadmatch-static"

_ROOT_REF_RE = re.compile(
    r"""([\"'])/(api|games|static|extras|history|stars|difficulties)(?=([/\"']|$))"""
)
_ROOT_HREF_RE = re.compile(r"""(href=)([\"'])/([\"'])""")


class StaticBuildError(RuntimeError):
    pass


def normalize_base_path(value: str) -> str:
    """Return either an empty string or a leading-slash path without trailing /."""
    base = (value or "").strip()
    if not base or base == "/":
        return ""
    if not base.startswith("/"):
        base = "/" + base
    base = base.rstrip("/")
    if not re.fullmatch(r"/[A-Za-z0-9._~!$&'()*+,;=:@/-]+", base):
        raise StaticBuildError("base path contains unsupported characters: %r" % base)
    return base


def rewrite_root_urls(text: str, base_path: str) -> str:
    """Prefix root-relative site URLs so project Pages work under /repo/."""
    base = normalize_base_path(base_path)
    if not base:
        return text

    def repl(match: re.Match[str]) -> str:
        q, segment = match.group(1), match.group(2)
        return "%s%s/%s" % (q, base, segment)

    text = _ROOT_REF_RE.sub(repl, text)
    return _ROOT_HREF_RE.sub(
        lambda m: "%s%s%s/%s" % (m.group(1), m.group(2), base, m.group(3)),
        text,
    )


def inject_static_runtime(html: str, base_path: str) -> str:
    """Load the static API adapter before any page script executes."""
    base = normalize_base_path(base_path)
    root = base or ""
    config = json.dumps({
        "basePath": base,
        "dataRoot": (root + "/data") if root else "/data",
    }, ensure_ascii=False)
    tags = (
        "<script>window.BEADMATCH_STATIC=%s;</script>\n"
        '<script src="%s/static/static-api.js"></script>\n'
    ) % (config, root)
    if "<head>" in html:
        return html.replace("<head>", "<head>\n" + tags, 1)
    return tags + html


def _write_json(path: Path, data: object, *, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        text = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text + "\n", encoding="utf-8")


def _public_rows(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Drop local filesystem metadata before publishing puzzle indexes."""
    clean: List[Dict[str, object]] = []
    for row in rows:
        item = dict(row)
        item.pop("path", None)
        clean.append(item)
    return clean


def _extras_manifest() -> List[Dict[str, object]]:
    extras: List[Dict[str, object]] = []
    for path in sorted((ROOT / "extras").glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        levels = data.get("levels") or []
        extras.append({
            "id": str(data.get("id") or path.stem),
            "name": str(data.get("name") or path.stem),
            "levels": [
                {
                    "level": index + 1,
                    "name": str((level or {}).get("name") or ""),
                    "short": str((level or {}).get("short") or ""),
                }
                for index, level in enumerate(levels)
                if isinstance(level, dict)
            ],
        })
    return extras


def _snapshot_page(client, route: str, destination: Path, base_path: str) -> None:
    response = client.get(route)
    if response.status_code != 200:
        raise StaticBuildError("%s returned HTTP %s" % (route, response.status_code))
    html = rewrite_root_urls(response.text, base_path)
    html = inject_static_runtime(html, base_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(html, encoding="utf-8")


def _copy_runtime(out: Path, base_path: str) -> None:
    static_dir = out / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(STATIC_API_JS, static_dir / "static-api.js")
    (out / ".nojekyll").write_text("", encoding="utf-8")

    # The plaza stylesheet and other shared browser assets.
    plaza_web = ROOT / "plaza" / "web"
    if plaza_web.is_dir():
        for item in plaza_web.iterdir():
            target = static_dir / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            else:
                shutil.copy2(item, target)

    for path in list(out.rglob("*.html")) + list(out.rglob("*.css")):
        text = path.read_text(encoding="utf-8")
        rewritten = rewrite_root_urls(text, base_path)
        if rewritten != text:
            path.write_text(rewritten, encoding="utf-8")


def _snapshot_games(client, out: Path, base_path: str,
                    game_ids: Optional[Iterable[str]] = None) -> Dict[str, object]:
    site = client.get("/api/games")
    if site.status_code != 200:
        raise StaticBuildError("/api/games returned HTTP %s" % site.status_code)
    site_payload = site.json()
    wanted = set(game_ids or ())
    games = [
        game for game in site_payload.get("games", [])
        if not wanted or game.get("id") in wanted
    ]
    if wanted and {game["id"] for game in games} != wanted:
        missing = sorted(wanted - {game["id"] for game in games})
        raise StaticBuildError("unknown game ids: %s" % ", ".join(missing))

    for game in games:
        game_id = str(game["id"])
        api_base = str(game["api_base"])
        game_dir = out / "data" / "games" / game_id

        levels = client.get(api_base + "/levels")
        if levels.status_code != 200:
            raise StaticBuildError("%s/levels returned HTTP %s" % (game_id, levels.status_code))
        levels_payload = levels.json()
        _write_json(game_dir / "levels.json", levels_payload, pretty=True)

        listing = client.get(api_base + "/puzzles")
        if listing.status_code != 200:
            raise StaticBuildError("%s/puzzles returned HTTP %s" % (game_id, listing.status_code))
        listing_payload = listing.json()
        rows = listing_payload.get("puzzles")
        if not isinstance(rows, list):
            rows = listing_payload.get("demos")
        if not isinstance(rows, list):
            raise StaticBuildError("%s/puzzles has no puzzles/demos list" % game_id)
        rows = _public_rows(rows)
        _write_json(game_dir / "index.json", {"count": len(rows), "puzzles": rows})

        for row in rows:
            puzzle_id = str(row.get("id") or "").strip()
            if not puzzle_id:
                raise StaticBuildError("%s has a puzzle without id" % game_id)
            detail = client.get(
                "%s/puzzles/%s" % (api_base, quote(puzzle_id, safe=""))
            )
            if detail.status_code != 200:
                raise StaticBuildError(
                    "%s/%s returned HTTP %s" % (game_id, puzzle_id, detail.status_code)
                )
            _write_json(
                game_dir / "puzzles" / (quote(puzzle_id, safe="") + ".json"),
                detail.json(),
            )

        _snapshot_page(
            client,
            "/games/%s/" % game_id,
            out / "games" / game_id / "index.html",
            base_path,
        )
        web_dir = ROOT / "games" / game_id / "web"
        if web_dir.is_dir():
            shutil.copytree(
                web_dir,
                out / "games" / game_id / "static",
                dirs_exist_ok=True,
            )

    public_site = dict(site_payload)
    public_site["games"] = games
    _write_json(out / "data" / "site.json", public_site, pretty=True)
    return public_site


def _snapshot_extras(client, out: Path, base_path: str) -> List[Dict[str, object]]:
    extras = _extras_manifest()
    _write_json(out / "data" / "extras.json", extras, pretty=True)
    for extra in extras:
        _snapshot_page(
            client,
            "/extras/%s" % extra["id"],
            out / "extras" / str(extra["id"]) / "index.html",
            base_path,
        )
    return extras


def _prepare_output(out: Path) -> None:
    out = out.resolve()
    marker = out / MARKER
    if out.exists():
        if not marker.is_file():
            raise StaticBuildError(
                "refusing to replace non-static directory: %s "
                "(delete it manually or choose another --out)" % out
            )
        shutil.rmtree(out)
    out.mkdir(parents=True)
    _write_json(marker, {"format": 1})


def build_static(out: Path, *, base_path: str = "/BeadMatch",
                 game_ids: Optional[Iterable[str]] = None, client=None) -> Dict[str, object]:
    """Build the static snapshot. A TestClient may be injected by tests."""
    base = normalize_base_path(base_path)
    out = Path(out).resolve()
    _prepare_output(out)

    if client is None:
        os.environ["BEADMATCH_HISTORY"] = "off"
        state_dir = tempfile.TemporaryDirectory(prefix="beadmatch-static-state-")
        os.environ["BEADMATCH_DIFFICULTY_SETTINGS"] = str(Path(state_dir.name) / "difficulty.json")
        try:
            from fastapi.testclient import TestClient
            from plaza.server import app
            client = TestClient(app)
            summary = _build_with_client(client, out, base, game_ids)
        finally:
            state_dir.cleanup()
    else:
        summary = _build_with_client(client, out, base, game_ids)
    return summary


def _build_with_client(client, out: Path, base_path: str,
                       game_ids: Optional[Iterable[str]]) -> Dict[str, object]:
    site = _snapshot_games(client, out, base_path, game_ids)
    extras = _snapshot_extras(client, out, base_path)
    _snapshot_page(client, "/", out / "index.html", base_path)
    _snapshot_page(client, "/difficulties", out / "difficulties" / "index.html", base_path)
    _snapshot_page(client, "/history", out / "history" / "index.html", base_path)
    _snapshot_page(client, "/stars", out / "stars" / "index.html", base_path)
    _copy_runtime(out, base_path)

    marker = {
        "format": 1,
        "base_path": base_path,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "games": len(site.get("games", [])),
        "extras": len(extras),
    }
    _write_json(out / MARKER, marker, pretty=True)
    return marker


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export BeadMatch to a static site")
    parser.add_argument("--out", default="_site", help="output directory")
    parser.add_argument("--base-path", default="/BeadMatch",
                        help="GitHub Pages project path, for example /BeadMatch")
    parser.add_argument("--game", action="append", dest="games",
                        help="only export one game id (repeatable; default: all)")
    args = parser.parse_args(argv)

    try:
        marker = build_static(Path(args.out), base_path=args.base_path, game_ids=args.games)
    except Exception as exc:
        print("static export failed: %s" % exc, file=sys.stderr)
        return 1
    print("static export complete: %s games, %s extras -> %s" % (
        marker["games"], marker["extras"], Path(args.out).resolve()
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
