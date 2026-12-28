from contextlib import contextmanager
from pathlib import Path
from time import time_ns

from sqlalchemy import URL, Engine, create_engine, event

DEMO_PATH = Path(__file__).resolve().parents[1] / "auction.db"


def now_ms() -> int:
    return time_ns() // 1_000_000


def database(path: Path, timeout: float = 3) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"isolation_level": None, "timeout": timeout, "check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")

    return engine


@contextmanager
def transaction(engine: Engine, *, write: bool = False):
    # sqlite3's legacy mode does not begin a transaction on SELECT.
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
