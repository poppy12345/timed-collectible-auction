# Timed collectible auction

## Why

Two collectors should be able to follow one sale, see the minimum acceptable price and compete fairly even when they submit at the same instant. A late bid gives others time to respond. A points outage must leave accepted bids intact.

## What Changes

Build one working auction from the supplied demo data. Adapt the React and TypeScript client and Vite proxy, replace the small Express stub with FastAPI and retain SQLite. Provide a repeatable seed and a two-window demonstration. This change covers the MVP from viewing a card through expiry.

### User stories and scope

| As a collector, I want to… | How a reviewer can tell it works | Acceptance cases |
| --- | --- | --- |
| Inspect a card before bidding | See the image, title, grade, seller, price, history and remaining time on one page | V1–V5 |
| Know what I can bid and whether it counted | See the minimum and a clear result, even when someone else bids at the same time | B1–B8 |
| Respond to a late bid | See the new deadline and regain the opportunity to bid | E1–E3 |
| Receive points for each accepted bid | Earn 10 XP even if later outbid, with no delay waiting for the award | X1–X4 |
| Follow other bidders without reloading | See price changes in a second window and recover after disconnection | R1–R4 |

**Required outcomes** include the bid endpoint, minimum increment, same-price conflict, late extension, final five-second emphasis and failure isolation for XP. SSE, a worker that reconciles bids against XP receipts, status messages and an automated browser demo are implementation choices.

### Demo walkthrough

1. Seed a five-minute auction. Open the same URL in two windows and select different demo users.
2. Submit Rp 1.000.000 from both windows. Show one accepted record and the updated minimum of Rp 1.050.000. Use the automated race test for a reproducible simultaneous submission.
3. With four seconds left, have the other bidder submit Rp 1.050.000. Both windows should show about 34 seconds remaining and leave the urgent visual state.
4. Let time run out. Check that both windows stop accepting bids and the two successful bids eventually yield 20 XP in total.

## Capabilities

### New Capabilities

- `auction-view` — [Card, history, bidding controls and timer](specs/auction-view/spec.md)
- `bidding-engine` — [Price and concurrency rules](specs/bidding-engine/spec.md)
- `auction-extension` — [Deadline and extension rules](specs/auction-extension/spec.md)
- `xp-rewards` — [Asynchronous points and recovery](specs/xp-rewards/spec.md)
- `realtime-updates` — [Cross-window updates and recovery](specs/realtime-updates/spec.md)

### Modified Capabilities

None. This is the first change.

## Impact

One local API process, one SQLite file, one frontend development server. Keep the starter's two identities and auction identifier. Anyone can act as either demo bidder. Restrict the demo to local use. Accounts, payments, listings, fulfillment, multiple API replicas and hosted deployment are outside scope.

See the [README](../../../../README.md) for setup, assumptions, schema, concurrency, improvements and an AI review example. Read the [technical design](design.md) for the schema, assumptions and protocol, then the [task list](tasks.md) for the implementation order and release checks.
