import logging
from collections.abc import Callable
from threading import Event

from sqlalchemy import Engine

from .auction import Clock
from .db import transaction

log = logging.getLogger(__name__)


def award(engine: Engine, bid_id: int, clock: Clock) -> bool:
    """Commit a receipt and its XP together, even if another worker saw the same bid."""
    with transaction(engine, write=True) as conn:
        receipt = conn.exec_driver_sql(
            """INSERT INTO xp_awards (bid_id, awarded_at_ms) VALUES (?, ?)
               ON CONFLICT(bid_id) DO NOTHING""",
            (bid_id, clock()),
        )
        if not receipt.rowcount:
            return False
        updated = conn.exec_driver_sql(
            """UPDATE users SET xp = xp + c.xp_per_bid
               FROM bids AS b JOIN xp_rule_changes AS c ON c.id = b.xp_rule_change_id
               WHERE b.id = ? AND users.id = b.user_id""",
            (bid_id,),
        )
        if updated.rowcount != 1:
            raise RuntimeError("Missing reward recipient")
        return True


def process_pending(
    engine: Engine, clock: Clock, stop: Event, notify: Callable[[str], None] | None = None
) -> None:
    after = 0
    while not stop.is_set():
        with transaction(engine) as conn:
            pending = conn.exec_driver_sql(
                """SELECT b.id, b.auction_id FROM bids AS b
                   WHERE b.id > ? AND NOT EXISTS (
                       SELECT 1 FROM xp_awards AS a WHERE a.bid_id = b.id
                   ) ORDER BY b.id LIMIT 100""",
                (after,),
            ).all()
        if not pending:
            return
        for row in pending:
            if stop.is_set():
                return
            try:
                if award(engine, row.id, clock) and notify:
                    notify(row.auction_id)
            except Exception:
                log.exception("Failed to grant XP for bid %s", row.id)
        # Revisit failed bids next cycle so they cannot starve later bids.
        after = pending[-1].id


def run_worker(engine: Engine, clock: Clock, stop: Event, notify: Callable[[str], None]) -> None:
    while not stop.is_set():
        try:
            process_pending(engine, clock, stop, notify)
        except Exception:
            log.exception("Failed to process XP")
        stop.wait(1)
