from sqlalchemy import Engine

from .db import DEMO_PATH, database, now_ms, transaction

# Children first, so foreign keys never block a drop.
TABLES = ["xp_awards", "bids", "xp_rule_changes", "auctions", "users", "admins"]

SCHEMA = [
    """CREATE TABLE admins (
        id TEXT PRIMARY KEY NOT NULL,
        username TEXT UNIQUE NOT NULL
    ) STRICT""",
    """CREATE TABLE users (
        id TEXT PRIMARY KEY NOT NULL,
        username TEXT UNIQUE NOT NULL,
        xp INTEGER NOT NULL CHECK(xp >= 0)
    ) STRICT""",
    """CREATE TABLE auctions (
        id TEXT PRIMARY KEY NOT NULL,
        title TEXT NOT NULL,
        image_url TEXT NOT NULL,
        grade TEXT NOT NULL,
        seller_name TEXT NOT NULL,
        starting_price INTEGER NOT NULL CHECK(starting_price > 0),
        min_increment INTEGER NOT NULL CHECK(min_increment > 0),
        ends_at_ms INTEGER NOT NULL
    ) STRICT""",
    """CREATE TABLE xp_rule_changes (
        id INTEGER PRIMARY KEY,
        xp_per_bid INTEGER NOT NULL CHECK(xp_per_bid >= 0),
        admin_id TEXT REFERENCES admins(id),
        reason TEXT NOT NULL CHECK(length(trim(reason)) > 0),
        changed_at_ms INTEGER NOT NULL
    ) STRICT""",
    """CREATE TRIGGER xp_rule_changes_no_update BEFORE UPDATE ON xp_rule_changes
        BEGIN SELECT RAISE(ABORT, 'XP rule changes are append-only'); END""",
    """CREATE TRIGGER xp_rule_changes_no_delete BEFORE DELETE ON xp_rule_changes
        BEGIN SELECT RAISE(ABORT, 'XP rule changes are append-only'); END""",
    """CREATE TABLE bids (
        id INTEGER PRIMARY KEY,
        auction_id TEXT NOT NULL REFERENCES auctions(id),
        user_id TEXT NOT NULL REFERENCES users(id),
        amount INTEGER NOT NULL CHECK(amount > 0),
        xp_rule_change_id INTEGER NOT NULL REFERENCES xp_rule_changes(id),
        accepted_at_ms INTEGER NOT NULL,
        UNIQUE (auction_id, amount)
    ) STRICT""",
    """CREATE TABLE xp_awards (
        bid_id INTEGER PRIMARY KEY REFERENCES bids(id),
        awarded_at_ms INTEGER NOT NULL
    ) STRICT""",
]


def reset_demo(engine: Engine, start_ms: int) -> None:
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode = WAL").scalar_one()
    with transaction(engine, write=True) as conn:
        # Recreating the tables also upgrades a demo file seeded by an older schema.
        # The implicit delete of DROP TABLE fires no triggers, so the audit guards allow it.
        for table in TABLES:
            conn.exec_driver_sql(f"DROP TABLE IF EXISTS {table}")
        for statement in SCHEMA:
            conn.exec_driver_sql(statement)
        conn.exec_driver_sql(
            "INSERT INTO admins (id, username) VALUES (?, ?)", ("admin_1", "limestash_ops")
        )
        conn.exec_driver_sql(
            """INSERT INTO xp_rule_changes (xp_per_bid, admin_id, reason, changed_at_ms)
               VALUES (?, NULL, ?, ?)""",
            (10, "Initial demo value", start_ms),
        )
        conn.exec_driver_sql(
            "INSERT INTO users (id, username, xp) VALUES (?, ?, ?)",
            [("user_1", "jakarta_collector", 120), ("user_2", "poke_hunter_id", 340)],
        )
        conn.exec_driver_sql(
            """INSERT INTO auctions
               (id, title, image_url, grade, seller_name, starting_price, min_increment, ends_at_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "auc_001",
                "2023 Pokemon Charizard ex SAR #349",
                "/sv4a-349.webp",
                "PSA 10 GEM MINT",
                "IndoCardVault",
                950_000,
                50_000,
                start_ms + 300_000,
            ),
        )


if __name__ == "__main__":
    reset_demo(database(DEMO_PATH), now_ms())
    print("Demo reset. Auction auc_001 closes in five minutes.")
