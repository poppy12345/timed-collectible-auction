# Technical design

## Context

A collector opens a five-minute auction in two browser windows. Both may display the same price. The server has to decide which bids count, even if a client has an old price or a slow clock. The supplied client already selects a demo identity. The supplied server has no implemented write path.

## Goals / Non-Goals

Keep acceptance atomic, keep XP processing off the response path and make a two-window run easy to reproduce locally. A single process is sufficient for this demo. Production identity, payment and distributed event delivery are deferred.

## Decisions

Use Python 3.13, FastAPI, Pydantic and SQLAlchemy 2 for the new backend. This keeps the core concurrency logic in the team's most familiar language. Reuse React, Vite and TypeScript. Start with native fetch and EventSource because the page needs one snapshot and one stream.

### Product assumptions

| Question left open by the brief | Working decision | Example |
| --- | --- | --- |
| Can the opening bid equal the starting price? | Yes. Only a prior bid triggers the increment. | A 950,000 opening bid sets the next minimum to 1,000,000. |
| Is a multiple of the increment required? | Any integer amount at or above the minimum qualifies. | 1,000,001 is valid on an empty auction. |
| May the leader bid again? | Reject until someone else leads. This limits self-extension and XP farming by a single account. | Return 409 ALREADY_LEADING. |
| Which instant determines eligibility? | Use server UTC after obtaining the write lock. Check the current deadline on every bid. | At exactly zero remaining, reject. |
| How is the late window defined? | Include exactly 30 seconds. Add 30 seconds to the previous deadline each time the rule applies. | 4 seconds left becomes 34 seconds. |
| What happens at close? | Derive the result from the highest accepted bid. Leave a sale without bids unsold. | No separate settlement job. |

### Starter changes

Modify the project copy of the starter. Change the hardcoded `http://localhost:4000` in `client/src/App.tsx` to relative `/api` calls. Add `client/vite.config.ts` with an HTTP proxy to `http://127.0.0.1:8000` for both JSON and SSE. Confirm that the first event arrives before the stream closes. Replace the Express server and seed with the Python equivalents. Use a fresh demo file with integer `ends_at_ms` in place of `ends_at TEXT`, and drop stored `status`. No existing user data needs migration for this demo.

### Storage and invariants

```mermaid
erDiagram
    USERS ||--o{ BIDS : places
    AUCTIONS ||--o{ BIDS : receives
    BIDS ||--o| XP_AWARDS : receives
    USERS {
        string id PK
        string username UK
        int xp
    }
    AUCTIONS {
        string id PK
        string title
        string image_url
        string grade
        string seller_name
        int starting_price
        int min_increment
        bigint ends_at_ms
    }
    BIDS {
        int id PK
        string auction_id FK
        string user_id FK
        int amount
        bigint accepted_at_ms
    }
    XP_AWARDS {
        int bid_id PK, FK
        bigint awarded_at_ms
    }
```

- Use integer IDR and UTC epoch milliseconds in SQLite. Expose timestamps as UTC ISO 8601 strings with milliseconds. Validate positive safe integer amounts with strict Pydantic rules. The demo caps bids at 1,000,000,000,000 IDR. Larger amounts return 422. Return a null minimum and disable entry if another increment would exceed the cap.
- Require positive increments, nonnegative XP and a positive starting price, and positive bid amounts. Enable foreign keys per connection. Enforce unique `(auction_id, amount)`. Use the same index for highest-first history. The unique constraint alone cannot enforce a minimum increment.
- With no bids, `current_bid` is null and the first minimum is the starting price. Otherwise use the maximum accepted amount plus the increment for the next minimum. The highest row identifies the leader. Compute the final result using the same snapshot and server timestamp.
- Each bid is a durable obligation. A row in `xp_awards` records completion. The primary key enforces at most one receipt per bid. The bid path never accesses the awards table.
- Seed auction `auc_001`, users `user_1` and `user_2` at 120 and 340 XP, and a deadline five minutes from seed time. Use 950,000 IDR and a 50,000 increment so two fresh users can race at 1,000,000. Serve a local copy of the matching card from the client so the preview works offline. Use a separate database per test.

### HTTP contract

All paths start with `/api`. The Vite development proxy forwards these requests to FastAPI, including streaming responses. A caller-selected user ID is solely a local demo convenience.

| Method and path | Purpose | Success |
| --- | --- | --- |
| GET /auctions/{id} | Read one consistent snapshot including demo users | 200 JSON |
| POST /auctions/{id}/bids | Submit one bid for the selected user | 201 JSON after commit |
| GET /auctions/{id}/events | Subscribe to committed changes | 200 text/event-stream |

Example snapshot before any bids

```json
{
  "server_time": "2026-12-21T12:04:40.000Z",
  "auction": {
    "id": "auc_001",
    "title": "2023 Pokemon Charizard ex SAR #349",
    "image_url": "/sv4a-349.webp",
    "grade": "PSA 10 GEM MINT",
    "seller_name": "IndoCardVault",
    "starting_price": 950000,
    "min_increment": 50000,
    "current_bid": null,
    "minimum_next_bid": 950000,
    "ends_at": "2026-12-21T12:05:00.000Z",
    "status": "ACTIVE",
    "outcome": null,
    "winner": null
  },
  "bids": [],
  "users": [
    {"id": "user_1", "username": "jakarta_collector", "xp": 120},
    {"id": "user_2", "username": "poke_hunter_id", "xp": 340}
  ]
}
```

Snapshot fields under `auction` for each result

| status | outcome | winner | current_bid | minimum_next_bid |
| --- | --- | --- | --- | --- |
| ACTIVE, no bids | null | null | null | 950000 |
| ACTIVE, leading bid | null | null | 1000000 | 1050000 |
| ENDED, sold | SOLD | `{"user_id":"user_1","username":"jakarta_collector"}` | 1000000 | null |
| ENDED, no bids | UNSOLD | null | null | null |

Use `bids[0].user_id` for the current leader during bidding. Keep the authorized minimum independent of the selected user. Disable the form when that user leads.

Send `{"user_id":"user_1","amount":1000000}`. A successful response contains the new record in the same format used by the history array. Re-fetch the snapshot to refresh all fields. Display the stored XP total after refresh. A 201 confirms bid acceptance only.

```json
{
  "bid": {"id": 1, "user_id": "user_1", "amount": 1000000, "accepted_at": "2026-12-21T12:04:40.000Z"},
  "current_bid": 1000000,
  "minimum_next_bid": 1050000,
  "ends_at": "2026-12-21T12:05:30.000Z",
  "extended_by_seconds": 30
}
```

A competing request at 1,000,000 from user_2 receives HTTP 409

```json
{
  "error": {
    "code": "BID_ALREADY_PLACED",
    "message": "Another bidder already placed Rp 1.000.000. The minimum bid is now Rp 1.050.000.",
    "field": "amount",
    "current_bid": 1000000,
    "minimum_next_bid": 1050000,
    "ends_at": "2026-12-21T12:05:30.000Z"
  }
}
```

| Status | Error code | Client behavior |
| --- | --- | --- |
| 404 | AUCTION_NOT_FOUND or BIDDER_NOT_FOUND | Explain the missing item or identity. |
| 409 | BID_ALREADY_PLACED | Explain that another bidder already placed this amount. Show the new minimum. |
| 409 | ALREADY_LEADING | Refresh the selected user's leading state and disable bidding. |
| 409 | BID_TOO_LOW | Refresh and let the collector choose a new amount. |
| 409 | AUCTION_ENDED | Disable entry and fetch final results. |
| 422 | INVALID_BID | Explain the invalid field inline. |
| 500 | INTERNAL_ERROR | Show a generic failure and refresh before retrying. |
| 503 | AUCTION_BUSY | Explain temporary contention and offer a manual retry. |

Use `{"error":{"code":"INVALID_BID","message":"Enter a positive whole number.","field":"amount"}}` as the common shape. Map FastAPI's RequestValidationError to 422 and normalize HTTP exceptions. Use `field` values `amount`, `user_id` or null for malformed JSON and non-field errors. Include current price, minimum and deadline on price conflicts. Catch unexpected errors before response start with a sanitized 500, log diagnostics internally and align OpenAPI response models. Once streaming has started, disconnect and resynchronize on reconnect. Never replay an ambiguous POST automatically.

### Consistent reads

Use one transaction owner in SQLAlchemy. Under Python 3.13 sqlite3 legacy mode, set driver `isolation_level=None` on connect to disable implicit BEGIN and use explicit SQL as the first statement on a fresh connection. Avoid a second BEGIN hook or prior ORM queries. Commit or roll back promptly. Configure WAL at initialization and foreign keys and a bounded busy timeout per connection.

For GET, explicitly issue `BEGIN` before the first SELECT. Read auction, bids and users on that connection. Sample UTC once just after establishing the read snapshot. Use it for both status and server_time. Finish before serializing or streaming. With WAL, a concurrent writer can commit while the reader retains its original view. Reserve `BEGIN IMMEDIATE` for short writes. See [SQLAlchemy SQLite transaction control](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#transactions-with-sqlite-and-the-sqlite3-driver) and [SQLite transactions](https://www.sqlite.org/lang_transaction.html).

### Write path and concurrent bids

```mermaid
sequenceDiagram
    participant A as Alice
    participant B as Bob
    participant API as FastAPI
    participant DB as SQLite
    participant W as XP worker
    A->>API: Bid 1000000
    B->>API: Bid 1000000
    API->>DB: A obtains BEGIN IMMEDIATE
    API->>DB: B attempts BEGIN IMMEDIATE and waits
    API->>DB: A checks time and price, writes bid and deadline
    DB-->>API: A commits and releases lock
    API-->>A: 201 Created
    API->>DB: B obtains lock and reads new minimum 1050000
    API->>DB: B rolls back
    API-->>B: 409 BID_ALREADY_PLACED
    W->>DB: Find unawarded bid and grant XP separately
```

Either bidder can acquire the first lock. This diagram shows one valid order. The worker can run any time after commit.

1. Validate the request shape. Use a synchronous FastAPI handler for blocking SQLAlchemy work. Open a dedicated connection per operation and explicitly start `BEGIN IMMEDIATE` before any reads. Keep transaction control in one place to avoid an implicit nested begin.
2. Load the auction and bidder. Sample the injected UTC clock once after acquiring the lock. Reject a closed sale before checking the price. Use the same instant for eligibility, extension and the recorded bid.
3. Read the highest bid. Reject the current leader first. For another user matching the highest amount return BID_ALREADY_PLACED. For other insufficient offers return BID_TOO_LOW. An equal amount alone cannot establish overlapping requests, so the message describes the recorded bid without claiming concurrency. Insert the bid and extend the deadline if eligible in one transaction. Roll back both on failure.
4. Commit, release the connection and schedule a refresh without waiting for subscribers. Distinguish lock timeout from a price conflict.

### XP worker and notifications

Start a dedicated thread during FastAPI lifespan. Use its own connection for each operation. Scan committed bids without a matching receipt using `NOT EXISTS` in bounded read batches. Advance past failures and periodically wrap around. End the read before attempting a write. In a short `BEGIN IMMEDIATE` transaction, insert the receipt with `ON CONFLICT(bid_id) DO NOTHING`. Only if inserted, add 10 to the recorded bidder and verify exactly one user changed. Roll back the receipt and increment together on failure. A committed receipt makes retries safe. A missing receipt after a crash makes the bid discoverable on restart.

Use short lock waits for the worker, log failures and revisit missing receipts on the next one-second poll outside transactions and signal shutdown with a thread event. Join the worker before closing the hub. The shared SQLite writer is still a contention point. The handler never waits for XP completion or executes any reward SQL.

Capture the running event loop during lifespan. Both the [synchronous handler](https://fastapi.tiangolo.com/async/#path-operation-functions) and the worker schedule a synchronous, nonblocking hub callback via [loop.call_soon_threadsafe](https://docs.python.org/3.13/library/asyncio-eventloop.html#asyncio.loop.call_soon_threadsafe) after commit. Only the loop mutates subscriber queues. Coalesce signals, handle shutdown races and isolate scheduling errors from the committed result. See also [FastAPI validation handlers](https://fastapi.tiangolo.com/tutorial/handling-errors/#override-request-validation-exceptions).

### React data flow

| Component | What it owns |
| --- | --- |
| AuctionPage | Selected demo identity, authoritative snapshot, loading and connection state |
| AuctionTimer | Remaining time, urgent visual treatment and expiry checks until confirmed |
| BidForm | Draft amount, pending submit and feedback for the last attempt |
| BidHistory | Render immutable accepted records keyed by bid ID |

A snapshot is the latest server view. The form draft belongs to the user. Refreshing the snapshot must never silently raise a typed amount. Format IDR for display only.

- Fetch on mount, stream open, reconnect, tab focus, timer expiry and committed changes. An SSE `auction_changed` event carries only the auction ID. Coalesce refreshes and discard superseded responses. Periodically reconcile every 15 seconds in case a signal is lost. Close streams and timers on unmount.
- Estimate remaining time from the server timestamp and deadline, then subtract elapsed monotonic browser time. Recompute from the clock on each tick. Round positive fractions up for display. At local zero pause bidding and request a fresh snapshot. Keep one expiry request in flight. On ACTIVE recalibrate, restore eligible controls and schedule a new check after the returned remaining time plus 100 ms, even for the same deadline. On network failure retry with bounded backoff. Cancel superseded timers on a new deadline, ENDED or unmount. A 15-second fallback handles missing signals independently.
- Show failure recovery without losing the form draft. Use aria-live="polite" for accepted bids, being outbid, extensions, entering the last five seconds once per deadline, and final results. Use role="alert" for errors. Avoid announcing every tick. Provide a text label and larger type in the last five seconds. Disable animation under prefers-reduced-motion while retaining larger text.

## Risks / Trade-offs

SQLite serializes writers across all auctions, including reward updates. Measure lock contention before moving to PostgreSQL with a per-auction row lock. An in-process SSE hub serves a single API worker. Multiple replicas would need shared notifications. The complete history is reasonable for a five-minute demo. Paginate for larger sales. The starter image must be checked for relevance and availability before delivery.
