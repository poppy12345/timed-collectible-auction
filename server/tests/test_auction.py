from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.db import database
from app.main import create_app
from app.seed import reset_demo

URL = "/api/auctions/auc_001"


def test_seeded_auction(client):
    response = client.get(URL)
    assert response.status_code == 200
    snapshot = response.json()
    item = snapshot["auction"]
    assert item["id"] == "auc_001"
    assert item["status"] == "ACTIVE"
    assert item["winner"] is item["outcome"] is item["current_bid"] is None
    assert item["minimum_next_bid"] == item["starting_price"] == 950_000
    assert item["min_increment"] == 50_000
    assert snapshot["bids"] == []
    assert [user["xp"] for user in snapshot["users"]] == [120, 340]
    assert snapshot["xp_per_bid"] == 10
    end = datetime.fromisoformat(item["ends_at"])
    assert (end - datetime.fromisoformat(snapshot["server_time"])).total_seconds() == 300


def bid(client, amount, user="user_1"):
    return client.post(URL + "/bids", json={"user_id": user, "amount": amount})


def test_opening_and_minimum_increment(client):
    assert bid(client, 949_999).json()["error"]["code"] == "BID_TOO_LOW"
    first = bid(client, 950_000)
    assert first.status_code == 201
    assert first.json()["minimum_next_bid"] == 1_000_000
    assert bid(client, 999_999, "user_2").status_code == 409
    second = bid(client, 1_000_000, "user_2")
    assert second.status_code == 201
    data = client.get(URL).json()
    assert data["bids"] == [second.json()["bid"], first.json()["bid"]]
    assert data["auction"]["current_bid"] == 1_000_000
    assert data["auction"]["winner"] is None


@pytest.mark.parametrize("value", [True, -1, 0, 10.2, 950000.0, "950000", None, 10**12 + 1, 10**25])
def test_amount_must_be_a_positive_bounded_integer(client, value):
    response = bid(client, value)
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "amount"
    assert response.json()["error"]["code"] == "INVALID_BID"
    assert client.get(URL).json()["bids"] == []


def test_ceiling_removes_next_minimum(client):
    assert bid(client, 10**12).json()["minimum_next_bid"] is None
    assert client.get(URL).json()["auction"]["minimum_next_bid"] is None
    assert bid(client, 10**12, "user_2").status_code == 409


def test_reject_unknown_ids(client):
    assert client.get("/api/auctions/unknown").status_code == 404
    response = bid(client, 950_000, "unknown")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "BIDDER_NOT_FOUND"


@pytest.mark.parametrize("sold", [False, True])
def test_expiry(client, clock, sold):
    if sold:
        assert bid(client, 950_000).status_code == 201
    clock.now += 300_000
    response = bid(client, 1_000_000, "user_2")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "AUCTION_ENDED"
    item = client.get(URL).json()["auction"]
    assert item["status"] == "ENDED"
    assert item["minimum_next_bid"] is None
    assert item["outcome"] == ("SOLD" if sold else "UNSOLD")
    assert item["winner"] == (
        {"user_id": "user_1", "username": "jakarta_collector"} if sold else None
    )


def race(client, offers):
    start = Barrier(len(offers), timeout=10)

    def send(i):
        start.wait()
        return bid(client, offers[i], f"user_{1 + i % 2}")

    with ThreadPoolExecutor(len(offers)) as pool:
        return list(pool.map(send, range(len(offers))))


def test_equal_race(client):
    results = race(client, [1_000_000, 1_000_000])
    assert sorted(r.status_code for r in results) == [201, 409]
    error = next(r for r in results if r.status_code == 409).json()["error"]
    assert error["code"] == "BID_ALREADY_PLACED"
    assert "Another bidder already placed Rp 1.000.000" in error["message"]
    assert error["minimum_next_bid"] == 1_050_000
    assert len(client.get(URL).json()["bids"]) == 1


def test_leader_cannot_self_extend(client, clock):
    first = bid(client, 1_000_000).json()
    clock.now += 296_000
    rejected = bid(client, 1_050_000)
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "ALREADY_LEADING"
    assert client.get(URL).json()["auction"]["ends_at"] == first["ends_at"]
    assert bid(client, 1_050_000, "user_2").status_code == 201
    assert bid(client, 1_100_000).status_code == 201


@pytest.mark.parametrize(("remaining", "extra"), [(30_001, 0), (30_000, 30), (1, 30)])
def test_extension_boundaries(client, clock, remaining, extra):
    end = datetime.fromisoformat(client.get(URL).json()["auction"]["ends_at"])
    clock.now += 300_000 - remaining
    response = bid(client, 950_000).json()
    assert response["extended_by_seconds"] == extra
    actual = datetime.fromisoformat(client.get(URL).json()["auction"]["ends_at"])
    assert (actual - end).total_seconds() == extra


def test_failed_extension_rolls_back_bid_and_sanitizes_error(client, engine, clock):
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER fail_extension BEFORE UPDATE ON auctions
            BEGIN SELECT RAISE(ABORT, 'private failure'); END""")
    clock.now += 280_000
    original = client.get(URL).json()
    response = bid(client, 1_000_000)
    assert response.status_code == 500
    assert "private failure" not in response.text
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert client.get(URL).json() == original


def test_lock_timeout_is_not_a_price_conflict(engine, clock):
    other = database(engine.url.database, timeout=0.01)
    try:
        with (
            engine.connect() as conn,
            TestClient(
                create_app(other, clock, worker=False), raise_server_exceptions=False
            ) as waiting,
        ):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            assert waiting.get(URL).status_code == 200
            result = bid(waiting, 1_000_000)
            assert result.status_code == 503
            assert result.json()["error"]["code"] == "AUCTION_BUSY"
    finally:
        other.dispose()


def test_documented_errors_and_malformed_body(client):
    response = client.post(URL + "/bids", content="{", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["field"] is None
    path = client.get("/openapi.json").json()["paths"]["/api/auctions/{auction_id}/bids"]
    for status in ("404", "409", "422", "500", "503"):
        schema = path["post"]["responses"][status]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/ErrorResponse")


def test_burst_has_one_acceptance(client, engine):
    results = race(client, [1_000_000] * 100)
    assert sorted(r.status_code for r in results) == [201] + [409] * 99
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT amount FROM bids").all() == [(1_000_000,)]


def test_unequal_race(client):
    small, large = race(client, [1_000_000, 1_050_000])
    assert large.status_code == 201
    assert small.status_code in (201, 409)
    amounts = [b["amount"] for b in client.get(URL).json()["bids"]]
    assert amounts == ([1_050_000, 1_000_000] if small.status_code == 201 else [1_050_000])


def test_repeated_extensions_use_updated_deadline(client, clock):
    clock.now += 280_000
    assert bid(client, 950_000).json()["extended_by_seconds"] == 30
    clock.now += 1_000
    assert bid(client, 1_000_000, "user_2").json()["extended_by_seconds"] == 0
    clock.now += 39_000
    assert bid(client, 1_050_000).json()["extended_by_seconds"] == 30


def test_reset_demo(client, engine, clock):

    before = client.get(URL).json()
    assert bid(client, 950_000).status_code == 201
    reset_demo(engine, clock())
    assert client.get(URL).json() == before


def test_reseed_upgrades_previous_schema(client, engine, clock):
    before = client.get(URL).json()
    # Recreate a demo file seeded before configurable XP, including an awarded bid.
    with engine.begin() as conn:
        for table in ("xp_awards", "bids", "xp_rule_changes", "admins"):
            conn.exec_driver_sql(f"DROP TABLE {table}")
        conn.exec_driver_sql("""CREATE TABLE bids (
            id INTEGER PRIMARY KEY,
            auction_id TEXT NOT NULL REFERENCES auctions(id),
            user_id TEXT NOT NULL REFERENCES users(id),
            amount INTEGER NOT NULL CHECK(amount > 0),
            accepted_at_ms INTEGER NOT NULL,
            UNIQUE (auction_id, amount)
        ) STRICT""")
        conn.exec_driver_sql("""CREATE TABLE xp_awards (
            bid_id INTEGER PRIMARY KEY REFERENCES bids(id),
            awarded_at_ms INTEGER NOT NULL
        ) STRICT""")
        conn.exec_driver_sql(
            "INSERT INTO bids (auction_id, user_id, amount, accepted_at_ms) VALUES (?, ?, ?, ?)",
            ("auc_001", "user_1", 950_000, clock()),
        )
        conn.exec_driver_sql("INSERT INTO xp_awards VALUES (1, ?)", (clock(),))
    reset_demo(engine, clock())
    assert client.get(URL).json() == before
    assert bid(client, 950_000).status_code == 201


def test_snapshot_keeps_original_view_during_late_bid(client, engine, clock):

    clock.now += 290_000
    before = client.get(URL).json()

    def concurrent_write(conn, cursor, statement, *args):
        if statement.startswith("SELECT * FROM bids"):
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(bid, client, 950_000).result(timeout=5).status_code == 201

    # Use a separate reader engine so the injected writer cannot trigger its own hook.
    reader = database(engine.url.database)
    event.listen(reader, "before_cursor_execute", concurrent_write)
    try:
        with TestClient(create_app(reader, clock, worker=False)) as reading:
            assert reading.get(URL).json() == before
    finally:
        reader.dispose()
    after = client.get(URL).json()
    assert len(after["bids"]) == 1
    assert after["auction"]["ends_at"] != before["auction"]["ends_at"]


def test_bid_waiting_for_lock_rechecks_deadline(client, engine, clock):

    waiting = Event()

    def track(conn, cursor, statement, *args):
        if statement == "BEGIN IMMEDIATE":
            waiting.set()

    with ThreadPoolExecutor(1) as pool:
        with engine.connect() as writer:
            writer.exec_driver_sql("BEGIN IMMEDIATE")
            event.listen(engine, "before_cursor_execute", track)
            pending = pool.submit(bid, client, 950_000)
            assert waiting.wait(2)
            clock.now += 300_000
        assert pending.result(timeout=5).json()["error"]["code"] == "AUCTION_ENDED"


def test_unknown_route_error_envelope(client):
    response = client.get("/api/missing")
    assert response.status_code == 404
    assert response.json()["error"]["field"] is None


def test_bid_acceptance_does_not_need_reward_storage(client, engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE xp_awards")
    assert bid(client, 950_000).status_code == 201
    assert client.get(URL).json()["auction"]["current_bid"] == 950_000
