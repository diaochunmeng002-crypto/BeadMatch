"""串珠算术接口：先提供“凑10”组，再按第一个加数提供其余基础组合。"""

from __future__ import annotations

import argparse
import os
import random
from pathlib import Path
from typing import Dict, Optional, Sequence

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from plaza import history
from plaza.nocache import keep_fresh

from .core import facts as f

GAME_DIR = Path(__file__).resolve().parent
WEB_DIR = Path(os.environ.get("BEADMATHFACTS_WEB") or (GAME_DIR / "web"))

router = APIRouter(tags=["mathfacts"])


@router.get("/health")
def health() -> Dict[str, object]:
    return {"ok": True, "game": "mathfacts", "combinations": len(f.all_facts())}


@router.get("/levels")
def levels() -> Dict[str, object]:
    rows = f.list_levels()
    return {"levels": rows, "total": sum(row["count"] for row in rows)}


@router.get("/puzzles")
def puzzles(level: Optional[int] = Query(None, ge=1, le=6)) -> Dict[str, object]:
    rows = [
        fact for fact in f.all_facts()
        if level is None or fact.level == level
    ]
    return {
        "count": len(rows),
        "puzzles": [f.fact_payload(fact) for fact in rows],
    }


@router.get("/puzzles/{fact_id}")
def card(fact_id: str) -> Dict[str, object]:
    try:
        fact = f.load_fact(fact_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    payload = f.fact_payload(fact)
    history.record_served(game="mathfacts", payload=payload, source="by_id")
    return payload


@router.get("/random")
def api_random(
    level: int = Query(1, ge=1, le=6),
    exclude: Optional[str] = Query(None),
) -> Dict[str, object]:
    try:
        pool = f.facts_for_level(level)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    available = [fact for fact in pool if fact.id != exclude]
    if not available:
        available = pool
    fact = random.choice(available)
    payload = f.fact_payload(fact)
    payload["pool_size"] = len(available)
    history.record_served(game="mathfacts", payload=payload, source="random")
    return payload


@router.get("/next")
def api_next(
    level: int = Query(1, ge=1, le=6),
    after: Optional[str] = Query(None),
) -> Dict[str, object]:
    """按固定顺序返回下一题；当前组最后一题之后回到第一题。"""
    try:
        pool = f.facts_for_level(level)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    index = next((i for i, fact in enumerate(pool) if fact.id == after), -1)
    fact = pool[(index + 1) % len(pool)]
    payload = f.fact_payload(fact)
    payload["pool_size"] = len(pool)
    history.record_served(game="mathfacts", payload=payload, source="next")
    return payload


app = FastAPI(
    title="BeadMatch · 串珠算术",
    description="先练凑10和相同加数，再用两种颜色的珠子熟悉其余基础加法组合。",
    version="0.3.1",
)
app.include_router(router, prefix="/api/mathfacts")

_PLACEHOLDER = """<!doctype html>
<meta charset="utf-8">
<title>串珠算术（后端）</title>
<body style="font-family:sans-serif;padding:2rem;line-height:1.8">
<h1>串珠算术后端在跑</h1>
<p><a href="/api/mathfacts/levels">/levels</a> ·
   <a href="/api/mathfacts/random?level=1">/random?level=1</a></p>
</body>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    page = WEB_DIR / "index.html"
    return page.read_text(encoding="utf-8") if page.exists() else _PLACEHOLDER


WEB_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
keep_fresh(app)


def main(argv: Optional[Sequence[str]] = None) -> int:
    import uvicorn

    parser = argparse.ArgumentParser(description="单独跑串珠算术（广场请用 python run.py）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)
    uvicorn.run("games.mathfacts.api:app" if args.reload else app,
                host=args.host, port=args.port, reload=args.reload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
