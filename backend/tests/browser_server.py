"""Loopback-only Playwright fixture. The demo app never imports this module."""

from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from app.db import database, now_ms, transaction
from app.main import create_app
from app.seed import reset_demo

if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        engine = database(Path(directory) / "browser.db")
        reset_demo(engine, now_ms())
        app = create_app(engine)

        @app.post("/api/test/reset")
        def reset():
            reset_demo(engine, now_ms())

        @app.post("/api/test/deadline")
        def deadline(remaining_ms: int):
            with transaction(engine, write=True) as conn:
                conn.exec_driver_sql(
                    "UPDATE auctions SET ends_at_ms = ?", (now_ms() + remaining_ms,)
                )

        uvicorn.run(
            app, host="127.0.0.1", port=8101, log_level="warning", timeout_graceful_shutdown=3
        )
        engine.dispose()
