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

from .auction import Clock, get_item, place_bid, rupiah, snapshot
from .contracts import MAX_BID, Accepted, AuctionError, BidRequest, ErrorResponse, Snapshot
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

    errors = {code: {"model": ErrorResponse} for code in (404, 422, 500, 503)}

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
    async def invalid_bid(request, exc):
        location = exc.errors()[0]["loc"]
        field = location[-1] if location and location[-1] in ("user_id", "amount") else None
        message = {
            "amount": f"Enter a whole IDR amount between {rupiah(1)} and {rupiah(MAX_BID)}.",
            "user_id": "Choose a bidder.",
        }.get(field, "Provide a valid JSON bid.")
        return failure(AuctionError(422, "INVALID_BID", message, field))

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
