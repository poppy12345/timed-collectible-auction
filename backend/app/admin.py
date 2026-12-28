from sqlalchemy import Connection, Engine

from .auction import Clock, current_rule, timestamp
from .contracts import Admin, AuctionError, XpRule, XpRuleChange, XpRuleRequest
from .db import transaction


def rule(conn: Connection) -> XpRule:
    rows = conn.exec_driver_sql(
        """SELECT c.id, c.xp_per_bid, c.admin_id, a.username, c.reason, c.changed_at_ms,
                  LAG(c.xp_per_bid) OVER (ORDER BY c.id) AS previous_xp_per_bid
           FROM xp_rule_changes AS c LEFT JOIN admins AS a ON a.id = c.admin_id
           ORDER BY c.id DESC"""
    ).mappings()
    changes = [
        XpRuleChange(
            id=row["id"],
            xp_per_bid=row["xp_per_bid"],
            previous_xp_per_bid=row["previous_xp_per_bid"],
            changed_by=Admin(admin_id=row["admin_id"], username=row["username"])
            if row["admin_id"]
            else None,
            reason=row["reason"],
            changed_at=timestamp(row["changed_at_ms"]),
        )
        for row in rows
    ]
    return XpRule(xp_per_bid=changes[0].xp_per_bid, changes=changes)


def read_rule(engine: Engine) -> XpRule:
    with transaction(engine) as conn:
        return rule(conn)


def change_rule(engine: Engine, request: XpRuleRequest, clock: Clock) -> tuple[XpRule, bool]:
    """Append a change unless the value is already in force, so a retried PUT adds nothing."""
    with transaction(engine, write=True) as conn:
        admin = conn.exec_driver_sql("SELECT 1 FROM admins WHERE id = ?", (request.admin_id,))
        if not admin.first():
            raise AuctionError(
                403, "ADMIN_REQUIRED", "Only an administrator can change the XP reward.", "admin_id"
            )
        changed = request.xp_per_bid != current_rule(conn).xp_per_bid
        if changed:
            conn.exec_driver_sql(
                """INSERT INTO xp_rule_changes (xp_per_bid, admin_id, reason, changed_at_ms)
                   VALUES (?, ?, ?, ?)""",
                (request.xp_per_bid, request.admin_id, request.reason, clock()),
            )
        return rule(conn), changed
