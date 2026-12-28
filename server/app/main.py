import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from .admin import change_rule, read_rule
from .auction import Clock, get_item, place_bid, rupiah, snapshot
from .contracts import (
    MAX_BID,
    MAX_REASON_LENGTH,
    MAX_XP_PER_BID,
    Accepted,
    AuctionError,
    BidRequest,
    ErrorResponse,
    Snapshot,
    XpRule,
    XpRuleRequest,
)
from .db import DEMO_PATH, database, now_ms, transaction
from .events import AuctionEvents
from .rewards import run_worker

log = logging.getLogger(__name__)


def create_app(
    engine: Engine | None = None, clock: Clock = now_ms, *, worker: bool = True
) -> FastAPI:
    owns_engine = engine is None
    engine = engine or database(DEMO_PATH)

    @asynccontextmanager
    async def lifespan(app):
        app.state.hub = AuctionEvents()
        stop = Event()
        thread = Thread(
            target=run_worker, args=(engine, clock, stop, app.state.hub.notify), name="xp-worker"
        )
        if worker:
            thread.start()
        try:
            yield
        finally:
            stop.set()
            if worker:
                await asyncio.to_thread(thread.join)
            if owns_engine:
                engine.dispose()

    app = FastAPI(title="Timed collectible auction", lifespan=lifespan)

    def documented(*codes):
        return {code: {"model": ErrorResponse} for code in codes}

    errors = documented(404, 422, 500, 503)

    @app.get("/api/auctions/{auction_id}", responses=errors)
    def read_auction(auction_id: str) -> Snapshot:
        return snapshot(engine, auction_id, clock)

    @app.post(
        "/api/auctions/{auction_id}/bids",
        status_code=201,
        responses={**errors, 409: {"model": ErrorResponse}},
    )
    def submit_bid(auction_id: str, offer: BidRequest) -> Accepted:
        result = place_bid(engine, auction_id, offer, clock)
        app.state.hub.notify(auction_id)
        return result

    @app.get(
        "/api/auctions/{auction_id}/events",
        response_class=StreamingResponse,
        responses={**errors, 200: {"content": {"text/event-stream": {}}}},
    )
    def stream(auction_id: str):
        with transaction(engine) as conn:
            get_item(conn, auction_id)
        return StreamingResponse(
            app.state.hub.subscribe(auction_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/admin/xp-rule", responses=documented(500, 503))
    def read_xp_rule() -> XpRule:
        return read_rule(engine)

    @app.put("/api/admin/xp-rule", responses=documented(403, 422, 500, 503))
    def update_xp_rule(change: XpRuleRequest) -> XpRule:
        result, changed = change_rule(engine, change, clock)
        if changed:
            app.state.hub.notify_all()
        return result

    register_errors(app)
    return app


def register_errors(app: FastAPI):
    def failure(exc: AuctionError):
        return JSONResponse({"error": exc.error}, status_code=exc.status)

    @app.exception_handler(AuctionError)
    async def auction_error(request, exc):
        return failure(exc)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        response = failure(AuctionError(exc.status_code, "HTTP_ERROR", str(exc.detail)))
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        if request.url.path.startswith("/api/admin/"):
            code, fallback = "INVALID_XP_RULE", "Provide a valid JSON XP rule."
            messages = {
                "admin_id": "Choose an administrator.",
                "xp_per_bid": f"Enter a whole number of XP from 0 to {MAX_XP_PER_BID:,}.",
                "reason": f"Give a reason of 1 to {MAX_REASON_LENGTH} characters.",
            }
        else:
            code, fallback = "INVALID_BID", "Provide a valid JSON bid."
            messages = {
                "amount": f"Enter a whole IDR amount between {rupiah(1)} and {rupiah(MAX_BID)}.",
                "user_id": "Choose a bidder.",
            }
        location = exc.errors()[0]["loc"]
        field = location[-1] if location and location[-1] in messages else None
        return failure(AuctionError(422, code, messages.get(field, fallback), field))

    @app.exception_handler(OperationalError)
    async def database_error(request, exc):
        if getattr(exc.orig, "sqlite_errorcode", None) in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            return failure(AuctionError(503, "AUCTION_BUSY", "Auction busy. Try again shortly."))
        return await internal_error(request, exc)

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        log.error("Unhandled auction request failure", exc_info=exc)
        return failure(
            AuctionError(500, "INTERNAL_ERROR", "Something went wrong. Refresh the auction.")
        )
