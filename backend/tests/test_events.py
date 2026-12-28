import asyncio
import json

import pytest
from httpx2 import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_stream_both_threads_and_disconnect(engine, clock):
    app = create_app(engine, clock)
    async with app.router.lifespan_context(app):
        stream = app.state.hub.subscribe("auc_001")
        assert await anext(stream) == ": connected\n\n"

        # Separate the bid and XP commits so their refresh signals cannot coalesce.
        with engine.begin() as conn:
            conn.exec_driver_sql("""CREATE TRIGGER pause_xp BEFORE INSERT ON xp_awards
                BEGIN SELECT RAISE(ABORT, 'paused'); END""")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
            response = await api.post(
                "/api/auctions/auc_001/bids", json={"user_id": "user_1", "amount": 950000}
            )
            assert response.status_code == 201
            for index in range(2):
                notice = await asyncio.wait_for(anext(stream), timeout=3)
                assert notice.startswith("event: auction_changed\n")
                assert json.loads(notice.split("data: ")[1]) == {"auction_id": "auc_001"}
                if index == 0:
                    with engine.begin() as conn:
                        conn.exec_driver_sql("DROP TRIGGER pause_xp")
            assert (await api.get("/api/auctions/auc_001")).json()["users"][0]["xp"] == 130
        await stream.aclose()
        assert not app.state.hub.subscribers


def test_shutdown_race_does_not_fail_committed_bid(client):
    closed = asyncio.new_event_loop()
    closed.close()
    client.app.state.hub.loop = closed
    result = client.post(
        "/api/auctions/auc_001/bids", json={"user_id": "user_1", "amount": 950_000}
    )
    assert result.status_code == 201
    assert client.get("/api/auctions/auc_001").json()["bids"] == [result.json()["bid"]]


@pytest.mark.anyio
async def test_no_signal_after_rollback(engine, clock):
    clock.now += 295_000
    with engine.begin() as conn:
        conn.exec_driver_sql("""CREATE TRIGGER fail_update BEFORE UPDATE ON auctions
            BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    app = create_app(engine, clock, worker=False)
    async with app.router.lifespan_context(app):
        stream = app.state.hub.subscribe("auc_001")
        await anext(stream)
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as api:
            result = await api.post(
                "/api/auctions/auc_001/bids", json={"user_id": "user_1", "amount": 950000}
            )
            assert result.status_code == 500
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(anext(stream), timeout=0.05)
        await stream.aclose()


@pytest.mark.anyio
async def test_rule_change_signals_every_auction_once_committed(engine, clock):
    app = create_app(engine, clock, worker=False)
    async with app.router.lifespan_context(app):
        auctions = ["auc_001", "auc_002"]
        streams = [app.state.hub.subscribe(auction) for auction in auctions]
        for stream in streams:
            await anext(stream)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:

            async def change(admin_id):
                rule = {"admin_id": admin_id, "xp_per_bid": 25, "reason": "Stream test"}
                return (await api.put("/api/admin/xp-rule", json=rule)).status_code

            assert await change("admin_1") == 200
            for stream, auction in zip(streams, auctions, strict=True):
                notice = await asyncio.wait_for(anext(stream), timeout=3)
                assert json.loads(notice.split("data: ")[1]) == {"auction_id": auction}
            assert (await api.get("/api/auctions/auc_001")).json()["xp_per_bid"] == 25

            assert await change("user_1") == 403
            assert await change("admin_1") == 200
            for stream in streams:
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(anext(stream), timeout=0.05)
        for stream in streams:
            await stream.aclose()
