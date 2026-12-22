from sqlalchemy import Engine

from .db import DEMO_PATH, database, now_ms, transaction

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY NOT NULL,
        username TEXT UNIQUE NOT NULL,
        xp INTEGER NOT NULL CHECK(xp >= 0)
    ) STRICT""",
    """CREATE TABLE IF NOT EXISTS auctions (
        id TEXT PRIMARY KEY NOT NULL,
        title TEXT NOT NULL,
        image_url TEXT NOT NULL,
        grade TEXT NOT NULL,
        seller_name TEXT NOT NULL,
        starting_price INTEGER NOT NULL CHECK(starting_price > 0),
        min_increment INTEGER NOT NULL CHECK(min_increment > 0),
        ends_at_ms INTEGER NOT NULL
    ) STRICT""",
    """CREATE TABLE IF NOT EXISTS bids (
        id INTEGER PRIMARY KEY,
        auction_id TEXT NOT NULL REFERENCES auctions(id),
        user_id TEXT NOT NULL REFERENCES users(id),
        amount INTEGER NOT NULL CHECK(amount > 0),
        accepted_at_ms INTEGER NOT NULL,
        UNIQUE (auction_id, amount)
    ) STRICT""",
    """CREATE TABLE IF NOT EXISTS xp_awards (
        bid_id INTEGER PRIMARY KEY REFERENCES bids(id),
        awarded_at_ms INTEGER NOT NULL
    ) STRICT""",
]


def reset_demo(engine: Engine, start_ms: int) -> None:
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode = WAL").scalar_one()
    with transaction(engine, write=True) as conn:
        for statement in SCHEMA:
            conn.exec_driver_sql(statement)
        conn.exec_driver_sql("DELETE FROM xp_awards")
        conn.exec_driver_sql("DELETE FROM bids")
        conn.exec_driver_sql("DELETE FROM auctions")
        conn.exec_driver_sql("DELETE FROM users")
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
