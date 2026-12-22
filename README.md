# Timed collectible auction

Two collectors compete for a graded card. The server decides which bids count, extends the sale after a late bid and awards 10 XP per accepted bid.

The FastAPI backend is ready for local use. The React client implements the [OpenSpec change](openspec/changes/archive/2026-12-22-implement-timed-auction/proposal.md).

## Run the API

Use Python 3.13, uv and SQLite 3.37 or later. Run these commands from the repository root. The seed command resets all bids, receipts and demo users in `backend/auction.db` and starts a five-minute sale. Stop the server before reseeding.

```sh
cd backend
uv sync --locked
uv run --locked python -m app.seed
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

Open [the interactive API docs](http://127.0.0.1:8000/docs). Use a single API process because the live stream uses in-process subscriptions. Demo identities have no authentication. Keep the demo local. Close browser tabs before stopping to avoid cancellation logs; the timeout bounds open SSE streams.

### Try a bid

In a second terminal, listen for refresh signals. Each `auction_changed` signal means the client should fetch the latest snapshot. A reconnect should also trigger a fresh GET.

```sh
curl -N http://127.0.0.1:8000/api/auctions/auc_001/events
```

In another terminal, run the following commands while the sale is active.

```sh
url=http://127.0.0.1:8000/api/auctions/auc_001
curl "$url"
curl -i -H 'Content-Type: application/json' -d '{"user_id":"user_1","amount":1000000}' "$url/bids"
curl -i -H 'Content-Type: application/json' -d '{"user_id":"user_2","amount":1000000}' "$url/bids"
```

Expect 201 followed by 409 BID_ALREADY_PLACED. This demonstrates the conflict message sequentially. The test suite also submits simultaneous offers. Refresh the snapshot after the next worker poll to see the first bidder's XP increase from 120 to 130.

## Run the client

Use Node.js 20 or later. With the API running, open another terminal at the repository root and run `cd client`, `npm ci`, then `npm run dev`. Open the local URL printed by Vite (normally http://127.0.0.1:5173). Vite proxies `/api` to http://127.0.0.1:8000 by default; set `AUCTION_API` if the backend uses another address.

To watch two collectors compete, open the page in two browser windows and switch the second one to `poke_hunter_id` with the bidder menu in the header. Each window keeps its own bidder and resets to `jakarta_collector` on reload. The sale ends five minutes after seeding unless late bids extend it. To start again, stop the API, rerun the seed command and restart the API.

## Verify the backend

Run in `backend/`. Tests use temporary SQLite files, separate from the local demo.

```sh
uv run --locked pytest -q
uv run --locked ruff check
uv run --locked ruff format --check
```

The [auction tests](backend/tests/test_auction.py) exercise a 100-request burst, stale reads, lock contention, extension boundaries and rollback. The [reward tests](backend/tests/test_rewards.py) inject database failures. The [stream tests](backend/tests/test_events.py) check delivery after commit and recovery when a notification cannot be scheduled.

## Verify the client

From `client/`, run `npm test` and `npm run build`. For browser tests, run `npm run test:e2e` with a Playwright Chromium browser installed, or `PLAYWRIGHT_CHANNEL=chrome npm run test:e2e` to use an installed Chrome. Playwright starts loopback-only servers and uses a temporary database; it does not reset `backend/auction.db`.

## Rules and assumptions

| Situation | Decision |
| --- | --- |
| Starting price | Rp 950.000. The starter seeded Rp 1.500.000, above the brief's Rp 1.000.000 example, so the seed lowers it to let that race run on a fresh auction. |
| First bid | The first bidder can offer the starting price. Before that, the highest bid is null. |
| Later bids | Offer at least Rp 50.000 above the highest bid. Any whole IDR amount meeting that minimum up to Rp 1.000.000.000.000 qualifies. A null next minimum also indicates that the cap prevents further bids. |
| Current leader | Wait for another user to take the lead. A rejected self-bid grants no XP and cannot extend the sale. |
| Two users offer Rp 1.000.000 on a fresh auction | One succeeds. The other gets HTTP 409 with a message explaining that another bidder already placed that amount. The next minimum is Rp 1.050.000. |
| Last 30 seconds | Each accepted bid with 0 < remaining time ≤ 30 seconds adds 30 seconds to the stored deadline. The server checks time after obtaining the write lock. |
| Last five seconds | The timer enlarges. Local zero triggers server confirmation. An active response starts another countdown and expiry check. |
| Result | While active, outcome and winner are null. At expiry, SOLD identifies the highest bidder as winner. UNSOLD has a null winner and price. Both closed states have a null next minimum. |

## Schema decisions

```mermaid
erDiagram
    USERS ||--o{ BIDS : places
    AUCTIONS ||--o{ BIDS : receives
    BIDS ||--o| XP_AWARDS : earns
    USERS {
        text id PK
        text username UK
        integer xp
    }
    AUCTIONS {
        text id PK
        text title
        text image_url
        text grade
        text seller_name
        integer starting_price
        integer min_increment
        integer ends_at_ms
    }
    BIDS {
        integer id PK
        text auction_id FK
        text user_id FK
        integer amount
        integer accepted_at_ms
    }
    XP_AWARDS {
        integer bid_id PK, FK
        integer awarded_at_ms
    }
```

- **Whole rupiah and UTC milliseconds.** Amounts are integer IDR and times are epoch milliseconds, so price and deadline comparisons are exact. The API returns times as ISO 8601 UTC strings.
- **Derived state.** There is no status or current-price column and no close job. Each read derives status, price, leader and result from the deadline and the bids in one transaction, so no stored copy can drift. Bid rows are never updated.
- **Constraints as a backstop.** `STRICT` tables, `CHECK` constraints and foreign keys reject invalid rows. `UNIQUE (auction_id, amount)` prevents two bids at one price even if application checks fail, and its index serves the highest-first history and leader lookup. The increment check relies on the write lock described below.
- **The bid is the XP work item.** An accepted bid records that 10 XP is owed. The worker writes the `xp_awards` receipt and the XP change in one transaction. The bid ID primary key turns a repeat attempt into a no-op.

The [design](openspec/changes/archive/2026-12-22-implement-timed-auction/design.md) has the full API contract and examples.

## Concurrency and recovery

Each GET explicitly begins a read transaction so a concurrent bid cannot split price, history and deadline across different snapshots. Each bid starts with `BEGIN IMMEDIATE`, reads the latest leader, checks time and price, and commits the bid and any extension together. A second writer must recheck the committed state. A lock timeout returns 503 and a price conflict returns 409.

The bid itself records the obligation to grant XP. A separate worker finds bids without receipts. It inserts a receipt and increments XP in one short transaction. Duplicate attempts skip an existing receipt. A failed award leaves the bid available for the next one-second polling cycle. Notifications follow commit. The SQLite file still admits only one writer at a time, so reward transactions stay short.

## Improvements beyond the time limit

- Replace demo identity selection with authenticated accounts and rate limits. Blocking a single leader cannot prevent collusion across accounts.
- Measure write contention and reward lag. Consider PostgreSQL row locks if independent auctions start blocking each other.
- Add shared notifications before running multiple API replicas. Paginate long histories and monitor reward retries. Consider bounded exponential backoff and a review queue for persistent failures.

## AI assistance

**Instruction** — Design a way to award 10 XP without making bids depend on the reward service.

**Suggestion** — Write a pending XP event in the bid transaction and process it asynchronously.

**Review and change** — A failed event insert could roll back a valid bid. The revised design uses the accepted bid as the durable work item and writes a unique receipt only in the worker.

**Independent check** — A standalone SQLite experiment forced an XP update to fail after receipt insertion. Both previously committed bids remained, the receipt rolled back and XP stayed at 120. Retrying the selected award twice produced one receipt and 130 XP. The API tests also inject receipt and XP update failures, verify that another bidder still earns XP, and replay the original award after recovery.
