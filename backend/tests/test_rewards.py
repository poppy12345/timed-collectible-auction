from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.main import create_app
from app.rewards import award, process_pending

URL = "/api/auctions/auc_001"


def xp(api):
    return [u["xp"] for u in api.get(URL).json()["users"]]


def change_rule(conn, xp_per_bid, clock):
    conn.exec_driver_sql(
        """INSERT INTO xp_rule_changes (xp_per_bid, admin_id, reason, changed_at_ms)
           VALUES (?, 'admin_1', 'Test change', ?)""",
        (xp_per_bid, clock()),
    )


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


def test_pending_award_keeps_rule_from_acceptance(client, engine, clock):
    first = client.post(URL + "/bids", json={"user_id": "user_1", "amount": 950_000})
    assert first.status_code == 201
    with engine.begin() as conn:
        change_rule(conn, 25, clock)
    second = client.post(URL + "/bids", json={"user_id": "user_2", "amount": 1_000_000})
    assert second.status_code == 201
    process_pending(engine, clock, Event())
    assert xp(client) == [130, 365]


def test_bid_waiting_for_rule_change_earns_new_value(client, engine, clock):
    waiting = Event()

    def track(conn, cursor, statement, *args):
        if statement == "BEGIN IMMEDIATE":
            waiting.set()

    with ThreadPoolExecutor(1) as pool, engine.connect() as admin:
        admin.exec_driver_sql("BEGIN IMMEDIATE")
        event.listen(engine, "before_cursor_execute", track)
        pending = pool.submit(
            client.post, URL + "/bids", json={"user_id": "user_1", "amount": 950_000}
        )
        assert waiting.wait(2)
        change_rule(admin, 25, clock)
        admin.exec_driver_sql("COMMIT")
        assert pending.result(timeout=5).status_code == 201
    process_pending(engine, clock, Event())
    assert xp(client) == [145, 340]
