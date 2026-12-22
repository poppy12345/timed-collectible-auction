from threading import Event
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.rewards import award, process_pending

URL = "/api/auctions/auc_001"


def xp(api):
    return [u["xp"] for u in api.get(URL).json()["users"]]


def test_worker_recovers_after_restart(client, engine, clock):
    for user, amount in [("user_1", 950_000), ("user_2", 1_000_000)]:
        result = client.post(URL + "/bids", json={"user_id": user, "amount": amount})
        assert result.status_code == 201
    assert xp(client) == [120, 340]
    with TestClient(create_app(engine, clock)) as restarted:
        limit = monotonic() + 2.5
        while xp(restarted) != [130, 350] and monotonic() < limit:
            sleep(0.02)
        assert xp(restarted) == [130, 350]


@pytest.mark.parametrize(
    "trigger",
    [
        "BEFORE INSERT ON xp_awards WHEN NEW.bid_id = 1",
        "BEFORE UPDATE OF xp ON users WHEN OLD.id = 'user_1'",
    ],
)
def test_reward_failure_isolated_and_retryable(client, engine, clock, trigger):
    with engine.begin() as conn:
        conn.exec_driver_sql(f"""CREATE TRIGGER block_xp {trigger}
            BEGIN SELECT RAISE(ABORT, 'simulated reward failure'); END""")
    clock.now += 290_000
    first = client.post(URL + "/bids", json={"amount": 1_000_000, "user_id": "user_1"})
    assert first.status_code == 201
    assert first.json()["extended_by_seconds"] == 30
    assert (
        client.post(URL + "/bids", json={"amount": 1_050_000, "user_id": "user_2"}).status_code
        == 201
    )
    process_pending(engine, clock, Event())
    assert xp(client) == [120, 350]
    assert len(client.get(URL).json()["bids"]) == 2
    with engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT bid_id FROM xp_awards").all() == [(2,)]
        conn.exec_driver_sql("DROP TRIGGER block_xp")
    process_pending(engine, clock, Event())
    assert award(engine, first.json()["bid"]["id"], clock) is False
    assert xp(client) == [130, 350]
