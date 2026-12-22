from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app.db import database
from app.main import create_app
from app.seed import reset_demo


@dataclass
class Clock:
    now: int = 1_800_000_000_000

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def engine(tmp_path, clock):
    db = database(tmp_path / "auction.db")
    reset_demo(db, clock())
    yield db
    db.dispose()


@pytest.fixture
def client(engine, clock):
    with TestClient(create_app(engine, clock, worker=False), raise_server_exceptions=False) as api:
        yield api
