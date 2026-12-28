# Technical design

## Context

Each accepted bid is the durable work item for its XP. The worker later inserts an `xp_awards` receipt and adds a hardcoded 10 XP to the bidder in one transaction. Bids, awards and every other write share one SQLite writer lock. Demo identities have no authentication; the client picks a bidder with `user_id`.

## Goals / Non-Goals

Let a demo administrator change the XP per accepted bid without a release. Apply a change to every bid accepted after it commits, keep pending awards at the value from acceptance and record who changed the value, when and why.

Real authentication and roles, per-auction or per-user rules, scheduled changes, retroactive XP adjustments and an admin page are out of scope. Administrators use `/docs` or curl.

## Decisions

### Product assumptions

| Question | Working decision | Example |
| --- | --- | --- |
| Who can change the reward? | A seeded administrator selected by `admin_id`, like the demo bidders. Administrators are not bidders. | `admin_1` (`limestash_ops`) |
| Which values are allowed? | Whole numbers from 0 to 1,000. 0 pauses rewards without stopping the worker. | 25 for a weekend promotion |
| Which bids earn a new value? | Bids accepted after the change commits. The write lock orders changes and bids. | A bid waiting for the lock during a change earns the new value. |
| What happens to pending awards? | They keep the value from acceptance. | Bid at 10, change to 25, worker catches up: +10 |
| Is a reason required? | Yes, 1 to 200 characters after trimming. | "Weekend promotion" |
| Is resubmitting the current value a change? | No. Return 200 without an entry, so a retried request cannot duplicate the trail. | Two PUTs of 25 add one entry. |
| Who can read the trail? | Anyone with access to the local demo. GET takes no identity. | |

### Storage and invariants

```mermaid
erDiagram
    ADMINS ||--o{ XP_RULE_CHANGES : makes
    XP_RULE_CHANGES ||--o{ BIDS : "sets reward of"
    USERS ||--o{ BIDS : places
    AUCTIONS ||--o{ BIDS : receives
    BIDS ||--o| XP_AWARDS : earns
    ADMINS {
        text id PK
        text username UK
    }
    XP_RULE_CHANGES {
        integer id PK
        integer xp_per_bid
        text admin_id FK "null for the seeded rule"
        text reason
        integer changed_at_ms
    }
    BIDS {
        integer id PK
        text auction_id FK
        text user_id FK
        integer amount
        integer xp_rule_change_id FK
        integer accepted_at_ms
    }
```

`USERS`, `AUCTIONS` and `XP_AWARDS` are unchanged.

- **One append-only table is both the rule and its audit trail.** The newest `xp_rule_changes` row is the rule in force, so a change is a single insert and the value cannot drift from its record. Triggers abort every UPDATE and DELETE. The previous value is derived with `LAG(xp_per_bid) OVER (ORDER BY id)` instead of being stored. Each change holds the write lock and rows are never deleted, so IDs follow commit order.
- **Each bid references the rule in force.** The bid transaction stores the ID of the newest change in `bids.xp_rule_change_id` after validation, under the same `BEGIN IMMEDIATE` lock as the insert. The worker joins that change and adds its `xp_per_bid` instead of a constant. Change rows are append-only, so the reference fixes the reward as firmly as a copy would, and it also shows who set the value and why. A repeated value such as 10 → 25 → 10 still leads to the right change. The bid path still never reads or writes `xp_awards`.
- **Administrators are a separate table.** They never appear in the bidder menu or the snapshot and cannot bid. A bidder ID does not grant administrator access.
- **Constraints stay structural.** `CHECK(xp_per_bid >= 0)`, a nonblank reason, a foreign key from each change to `admins` and a required foreign key from each bid to its change back up the application. The API enforces the 1,000 XP cap and the 200-character reason limit, as it does for the bid cap.
- **Seed.** Add `admin_1` (`limestash_ops`) and one rule row of 10 XP with no administrator, the reason "Initial demo value" and the seed time.

### Alternatives considered

| Alternative | Reason rejected |
| --- | --- |
| A settings row plus a separate audit table | Every change needs two writes that must stay in step, and the settings row is mutable. |
| Look up the rule when the worker awards XP | A pending award would earn a value set after its bid was accepted. |
| Match bids to rules by `accepted_at_ms` | Equal milliseconds and clock adjustments make timestamps ambiguous. The write lock already defines the order. |
| Copy the XP value onto each bid | A repeated value such as 10 → 25 → 10 cannot show which change set a bid's reward, and the copy has no foreign key to the trail. |
| Also copy the value onto each bid, guarded by a composite foreign key to the change's ID and value | Deferred. Nothing shows a bid's XP yet, and the worker's join is a primary key lookup that added about 0.2 µs per row in a 100,000-bid test. Revisit if bid history shows each bid's XP or bids are exported to systems without the trail. |

### HTTP contract

`admin_id` is a caller-selected demo identity, like `user_id`, and not authentication.

| Method and path | Purpose | Success |
| --- | --- | --- |
| GET /api/admin/xp-rule | Read the value in force and every change, newest first | 200 JSON |
| PUT /api/admin/xp-rule | Change the XP per accepted bid | 200 JSON after commit |

Send `{"admin_id":"admin_1","xp_per_bid":25,"reason":"Weekend promotion"}`. PUT is idempotent: resubmitting the value in force returns the same body without a new entry. Both operations return the same shape.

```json
{
  "xp_per_bid": 25,
  "changes": [
    {
      "id": 2,
      "xp_per_bid": 25,
      "previous_xp_per_bid": 10,
      "changed_by": {"admin_id": "admin_1", "username": "limestash_ops"},
      "reason": "Weekend promotion",
      "changed_at": "2026-12-24T09:30:00.000Z"
    },
    {
      "id": 1,
      "xp_per_bid": 10,
      "previous_xp_per_bid": null,
      "changed_by": null,
      "reason": "Initial demo value",
      "changed_at": "2026-12-24T09:00:00.000Z"
    }
  ]
}
```

| Status | Error code | When |
| --- | --- | --- |
| 403 | ADMIN_REQUIRED | `admin_id` is unknown or belongs to a bidder. Field `admin_id`. |
| 422 | INVALID_XP_RULE | Field `xp_per_bid`, `reason` or `admin_id`, or null for malformed JSON and unknown fields. |
| 500 | INTERNAL_ERROR | Unexpected failure. Nothing is committed and the message is sanitized. |
| 503 | AUCTION_BUSY | The write lock was not available in time. Retry. |

The validation handler picks INVALID_XP_RULE for paths under `/api/admin/` and keeps INVALID_BID elsewhere. Strict integers reject booleans, decimals and strings. The auction snapshot gains a top-level `"xp_per_bid": 10`, read in the same transaction as the auction, bids and users. Existing bid responses and error codes are unchanged.

### Ordering with bids

```mermaid
sequenceDiagram
    participant Admin
    participant Bidder
    participant API as FastAPI
    participant DB as SQLite
    participant W as XP worker
    Admin->>API: PUT xp_per_bid 25
    API->>DB: BEGIN IMMEDIATE, check administrator and current value
    Bidder->>API: Bid 1000000
    API->>DB: Bid waits for BEGIN IMMEDIATE
    API->>DB: Insert change and commit
    API-->>Admin: 200 with the updated trail
    API->>DB: Bid obtains the lock and reads change 2 (25 XP)
    API->>DB: Insert bid linked to change 2 and commit
    API-->>Bidder: 201 Created
    W->>DB: Receipt and +25 XP in one transaction
```

A change and a bid cannot overlap, so commit order decides which value applies. A bid that waited for the lock reads the committed change (X6). A bid that committed first keeps the old value even while its award is pending (X5).

### Notifications

After a committed change, `AuctionEvents.notify_all()` schedules one `auction_changed` signal for every open auction stream through `call_soon_threadsafe`. Clients already refetch the snapshot on that event, so the payload is unchanged. A rejected request or a value already in force sends no signal. A scheduling failure is logged and cannot undo the commit, as for bids.

### Reset and upgrade

`reset_demo` drops all tables, children first, then recreates and seeds them. A database seeded before this change upgrades on the next reseed instead of keeping a `bids` table without `xp_rule_change_id`. With foreign keys enabled, DROP TABLE performs an implicit DELETE that fires no triggers, so the append-only triggers do not block a reset. Tests and the browser test server keep calling `reset_demo`.

## Risks / Trade-offs

- [Risk] Anyone who can reach the API can name `admin_1` and change rewards. → Keep the demo on loopback as the README instructs. Authenticated administrator roles are listed as an improvement.
- [Risk] A server started on a database seeded before this change returns 500 because the new tables are missing. → The README tells users to reseed after pulling, and the seed upgrades the schema.
- [Risk] Reseeding erases the audit trail together with bids and XP. → Accepted for a disposable demo. A production system would migrate in place.
- [Risk] Bids reference their change, so editing a change row outside the API would alter the reward of every bid that references it, including pending awards. → Triggers abort every UPDATE and DELETE on changes and tests cover both. Only a reseed removes changes, and it drops the bids first.
- [Risk] Rule changes share the single SQLite writer with bids and awards. → Changes are rare and short. A lock timeout returns 503 AUCTION_BUSY.
- [Trade-off] GET returns the whole trail. → The demo creates few changes. Paginate if changes become frequent.
- [Trade-off] A bid accepted at 0 XP still gets a receipt with no XP change. → This keeps one worker path and an explicit record that the award was processed.

## Migration Plan

1. Stop the API, pull and run `uv run --locked python -m app.seed`, then restart. Demo bids, XP and the rule history reset.
2. To roll back, stop the API, check out the previous commit, delete `backend/auction.db*` and run its seed. The previous seed only creates missing tables, so it would keep the new `bids` table, whose `xp_rule_change_id` column it cannot fill.
