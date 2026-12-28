from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from threading import Barrier, Event

import pytest
from sqlalchemy.exc import IntegrityError

from app.rewards import process_pending
from app.seed import reset_demo

RULE = "/api/admin/xp-rule"
URL = "/api/auctions/auc_001"
ADMIN = {"admin_id": "admin_1", "username": "limestash_ops"}
VALID = {"admin_id": "admin_1", "xp_per_bid": 25, "reason": "Weekend promotion"}
MISSING = object()


def change(client, xp_per_bid, reason="Weekend promotion", admin_id="admin_1"):
    return client.put(RULE, json={"admin_id": admin_id, "xp_per_bid": xp_per_bid, "reason": reason})


def bid(client, amount, user="user_1"):
    return client.post(URL + "/bids", json={"user_id": user, "amount": amount})


def test_administrator_raises_reward(client):
    response = change(client, 25)
    assert response.status_code == 200
    rule = response.json()
    assert rule["xp_per_bid"] == 25
    assert rule["changes"][0] == {
        "id": 2,
        "xp_per_bid": 25,
        "previous_xp_per_bid": 10,
        "changed_by": ADMIN,
        "reason": "Weekend promotion",
        "changed_at": "2027-01-15T08:00:00.000Z",
    }
    assert client.get(RULE).json() == rule
    assert client.get(URL).json()["xp_per_bid"] == 25


def test_boundaries_are_accepted_and_reason_is_trimmed(client):
    reason = "x" * 200
    response = change(client, 1_000, reason=f"  {reason}  ")
    assert response.status_code == 200
    assert response.json()["changes"][0]["reason"] == reason
    assert change(client, 0, reason="Pause rewards").status_code == 200
    assert client.get(URL).json()["xp_per_bid"] == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("xp_per_bid", MISSING),
        ("xp_per_bid", -1),
        ("xp_per_bid", 2.5),
        ("xp_per_bid", 25.0),
        ("xp_per_bid", "25"),
        ("xp_per_bid", True),
        ("xp_per_bid", 1_001),
        ("reason", MISSING),
        ("reason", "   "),
        ("reason", "x" * 201),
        ("admin_id", ""),
    ],
)
def test_invalid_change_is_rejected(client, field, value):
    before = client.get(RULE).json()
    body = {**VALID, field: value}
    if value is MISSING:
        del body[field]
    response = client.put(RULE, json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_XP_RULE"
    assert response.json()["error"]["field"] == field
    assert client.get(RULE).json() == before


@pytest.mark.parametrize("admin_id", ["unknown", "user_1"])
def test_only_an_administrator_can_change_the_reward(client, admin_id):
    before = client.get(RULE).json()
    response = change(client, 25, admin_id=admin_id)
    assert response.status_code == 403
    assert response.json()["error"] == {
        "code": "ADMIN_REQUIRED",
        "message": "Only an administrator can change the XP reward.",
        "field": "admin_id",
    }
    assert client.get(RULE).json() == before


def test_value_in_force_adds_no_entry(client):
    before = client.get(RULE).json()
    response = change(client, 10, reason="Retry")
    assert response.status_code == 200
    assert response.json() == before


def test_audit_trail_lists_every_change_newest_first(client, engine, clock):
    clock.now += 60_000
    change(client, 25)
    clock.now += 60_000
    change(client, 15, reason="Promotion ended")
    rule = client.get(RULE).json()
    assert rule["xp_per_bid"] == 15
    assert [
        (c["xp_per_bid"], c["previous_xp_per_bid"], c["changed_by"], c["reason"], c["changed_at"])
        for c in rule["changes"]
    ] == [
        (15, 25, ADMIN, "Promotion ended", "2027-01-15T08:02:00.000Z"),
        (25, 10, ADMIN, "Weekend promotion", "2027-01-15T08:01:00.000Z"),
        (10, None, None, "Initial demo value", "2027-01-15T08:00:00.000Z"),
    ]
    reset_demo(engine, clock())
    assert [c["xp_per_bid"] for c in client.get(RULE).json()["changes"]] == [10]


def test_documented_errors_and_malformed_body(client):
    for content in ("{", '{"admin_id":"admin_1","xp_per_bid":25,"reason":"x","extra":1}'):
        response = client.put(RULE, content=content, headers={"Content-Type": "application/json"})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_XP_RULE"
        assert response.json()["error"]["field"] is None
    path = client.get("/openapi.json").json()["paths"][RULE]
    for status in ("403", "422", "500", "503"):
        schema = path["put"]["responses"][status]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/ErrorResponse")


def test_concurrent_changes_are_recorded_once_in_commit_order(client):
    values = [20, 30, 40, 50]
    start = Barrier(len(values), timeout=10)

    def send(value):
        start.wait()
        return change(client, value, reason=f"Set {value}")

    with ThreadPoolExecutor(len(values)) as pool:
        results = list(pool.map(send, values))
    assert [r.status_code for r in results] == [200] * len(values)
    assert [r.json()["xp_per_bid"] for r in results] == values
    rule = client.get(RULE).json()
    assert sorted(c["xp_per_bid"] for c in rule["changes"][:-1]) == values
    for newer, older in pairwise(rule["changes"]):
        assert newer["id"] > older["id"]
        assert newer["previous_xp_per_bid"] == older["xp_per_bid"]
    assert (
        client.get(URL).json()["xp_per_bid"]
        == rule["xp_per_bid"]
        == rule["changes"][0]["xp_per_bid"]
    )


def test_failed_audit_write_changes_nothing(client, engine):
    before = client.get(RULE).json()
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER fail_audit BEFORE INSERT ON xp_rule_changes
            BEGIN SELECT RAISE(ABORT, 'private failure'); END""")
    response = change(client, 25)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "private failure" not in response.text
    assert client.get(RULE).json() == before
    assert client.get(URL).json()["xp_per_bid"] == 10


def test_each_bid_references_the_change_in_force(client, engine, clock):
    assert bid(client, 950_000).status_code == 201
    assert change(client, 25).status_code == 200
    assert bid(client, 1_000_000, user="user_2").status_code == 201
    assert change(client, 10, reason="Promotion ended").status_code == 200
    assert bid(client, 1_050_000).status_code == 201
    process_pending(engine, clock, Event())
    with engine.connect() as conn:
        sources = conn.exec_driver_sql(
            """SELECT c.xp_per_bid, c.admin_id, c.reason FROM bids AS b
               JOIN xp_rule_changes AS c ON c.id = b.xp_rule_change_id ORDER BY b.id"""
        ).all()
    assert sources == [
        (10, None, "Initial demo value"),
        (25, "admin_1", "Weekend promotion"),
        (10, "admin_1", "Promotion ended"),
    ]
    assert [u["xp"] for u in client.get(URL).json()["users"]] == [140, 365]


@pytest.mark.parametrize(
    "statement", ["UPDATE xp_rule_changes SET xp_per_bid = 99", "DELETE FROM xp_rule_changes"]
)
def test_audit_entries_cannot_be_edited_or_deleted(engine, statement):
    with pytest.raises(IntegrityError, match="append-only"), engine.begin() as conn:
        conn.exec_driver_sql(statement)
