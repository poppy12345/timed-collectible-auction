from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, Row

from .contracts import MAX_BID, Accepted, AuctionError, Bid, BidRequest, Snapshot
from .db import transaction

Clock = Callable[[], int]


def timestamp(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S") + f".{millis:03}Z"


def get_item(conn: Connection, auction_id: str):
    item = (
        conn.exec_driver_sql("SELECT * FROM auctions WHERE id = ?", (auction_id,))
        .mappings()
        .one_or_none()
    )
    if not item:
        raise AuctionError(404, "AUCTION_NOT_FOUND", "Auction not found.")
    return item


def current_rule(conn: Connection) -> Row:
    """The newest audit entry is the rule in force."""
    return conn.exec_driver_sql(
        "SELECT id, xp_per_bid FROM xp_rule_changes ORDER BY id DESC LIMIT 1"
    ).one()


def snapshot(engine: Engine, auction_id: str, clock: Clock) -> Snapshot:
    with transaction(engine) as conn:
        item = dict(get_item(conn, auction_id))
        now = clock()
        history = conn.exec_driver_sql(
            "SELECT * FROM bids WHERE auction_id = ? ORDER BY amount DESC", (auction_id,)
        ).mappings()
        bids = [
            Bid(
                id=b["id"],
                user_id=b["user_id"],
                amount=b["amount"],
                accepted_at=timestamp(b["accepted_at_ms"]),
            )
            for b in history
        ]
        users = conn.exec_driver_sql("SELECT * FROM users ORDER BY id").mappings().all()
        xp_per_bid = current_rule(conn).xp_per_bid
    current = bids[0].amount if bids else None
    deadline = item.pop("ends_at_ms")
    ended = now >= deadline
    winner = None
    if ended and bids:
        user = next(user for user in users if user["id"] == bids[0].user_id)
        winner = {"user_id": user["id"], "username": user["username"]}
    return Snapshot.model_validate(
        {
            "server_time": timestamp(now),
            "auction": {
                **item,
                "ends_at": timestamp(deadline),
                "current_bid": current,
                "minimum_next_bid": None if ended else minimum(item, current),
                "status": "ENDED" if ended else "ACTIVE",
                "winner": winner,
                "outcome": ("SOLD" if winner else "UNSOLD") if ended else None,
            },
            "bids": bids,
            "users": [dict(user) for user in users],
            "xp_per_bid": xp_per_bid,
        }
    )


def rupiah(amount: int) -> str:
    return f"Rp {amount:,}".replace(",", ".")


def minimum(item, current: int | None) -> int | None:
    amount = item["starting_price"] if current is None else current + item["min_increment"]
    return amount if amount <= MAX_BID else None


def place_bid(engine: Engine, auction_id: str, offer: BidRequest, clock: Clock) -> Accepted:
    with transaction(engine, write=True) as conn:
        item = get_item(conn, auction_id)
        now = clock()
        if not conn.exec_driver_sql("SELECT 1 FROM users WHERE id = ?", (offer.user_id,)).first():
            raise AuctionError(404, "BIDDER_NOT_FOUND", "Bidder not found.", "user_id")
        deadline = item["ends_at_ms"]
        if now >= deadline:
            raise AuctionError(409, "AUCTION_ENDED", "This auction has ended.")
        leader = (
            conn.exec_driver_sql(
                """SELECT amount, user_id FROM bids WHERE auction_id = ?
                   ORDER BY amount DESC LIMIT 1""",
                (auction_id,),
            )
            .mappings()
            .first()
        )
        if leader and leader["user_id"] == offer.user_id:
            raise AuctionError(409, "ALREADY_LEADING", "You are already the highest bidder.")
        current = leader["amount"] if leader else None
        required = minimum(item, current)
        if required is None or offer.amount < required:
            message = "The auction has reached the bid limit."
            if required is not None:
                message = f"The minimum bid is now {rupiah(required)}."
            code = "BID_TOO_LOW"
            if offer.amount == current:
                code = "BID_ALREADY_PLACED"
                message = f"Another bidder already placed {rupiah(current)}. {message}"
            raise AuctionError(
                409,
                code,
                message,
                "amount",
                current_bid=current,
                minimum_next_bid=required,
                ends_at=timestamp(deadline),
            )
        # Holding the write lock, the bid owes whatever rule committed before it.
        row = conn.exec_driver_sql(
            """INSERT INTO bids (auction_id, user_id, amount, xp_rule_change_id, accepted_at_ms)
               VALUES (?, ?, ?, ?, ?)""",
            (auction_id, offer.user_id, offer.amount, current_rule(conn).id, now),
        )
        extension = 30 if deadline - now <= 30_000 else 0
        if extension:
            deadline += extension * 1000
            conn.exec_driver_sql(
                "UPDATE auctions SET ends_at_ms = ? WHERE id = ?", (deadline, auction_id)
            )
        return Accepted(
            bid=Bid(
                id=row.lastrowid,
                user_id=offer.user_id,
                amount=offer.amount,
                accepted_at=timestamp(now),
            ),
            current_bid=offer.amount,
            minimum_next_bid=minimum(item, offer.amount),
            ends_at=timestamp(deadline),
            extended_by_seconds=extension,
        )
