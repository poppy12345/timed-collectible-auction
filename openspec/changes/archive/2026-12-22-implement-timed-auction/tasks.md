# Implementation checklist

Each group starts with observable behavior. Run the smallest relevant test before implementation, record the failure, implement the change, then rerun and refactor. Case IDs refer to the [acceptance scenarios](proposal.md#user-stories-and-scope). Check a box only after verifying its result.

## 1. Establish the local demo

- [x] 1.1 Before any commit, verify the Git author and committer.
- [x] 1.2 Replace Express with FastAPI. Exclude private instructions and archives. Create the uv-managed Python 3.13 FastAPI project with SQLAlchemy 2, Pytest, an injectable UTC clock and independent temporary database fixtures. Lock dependencies.
- [x] 1.3 Write a fresh-seed test for V1. Create tables, constraints and indexes from the [design](design.md). Replace ends_at TEXT with ends_at_ms, derive status and seed a five-minute auction at 950,000 with two users. Match the seed image URL to the actual card and verify all example fields. Verify repeatable demo reset and isolation from test data.
- [x] 1.4 Implement GET /api/auctions/{id}. Test B8 with a writer between SELECTs under WAL and explicit read BEGIN. Assert sorted history, null fields, server time, 404, SOLD and UNSOLD.

## 2. Implement bidding and expiry

- [x] 2.1 Write API tests for B1–B3 and B6–B7. Reject repeat leaders without side effects. Override FastAPI 422, include nullable field, sanitize 500 and test the OpenAPI contract. Implement strict input validation, missing identities, safe integer bounds, minimum calculation and structured errors.
- [x] 2.2 Write B4–B5 using separate connections to one file with a synchronized start. Exercise two users racing at 1,000,000 on an empty auction (one 201 and one explicit 409 BID_ALREADY_PLACED), unequal bids and a 100-request equal-price burst. Assert HTTP outcomes and query stored rows independently.
- [x] 2.3 Implement POST /api/auctions/{id}/bids with immediate transactions, bounded lock waits and atomic bid plus deadline writes. Verify no XP SQL runs on this path. Demonstrate that the second writer rechecks price and expiry after acquiring its lock. Test busy timeout separately.
- [x] 2.4 Write E1–E3 using a controlled clock. Check 30,001, 30,000, 1 and 0 ms, repeated extensions and a forced rollback. Implement extension and verify no partial writes or phantom success events.

## 3. Deliver rewards and updates

- [x] 3.1 Cover X1–X4 with paused processing, a failing receipt insert, a forced XP update failure, duplicate processing and restart. Verify a 201 while processing is paused and a net increase of exactly 10 XP per accepted bid.
- [x] 3.2 Run a dedicated thread scanning bids without xp_awards. Test atomic receipt and XP writes, fixed one-second polling, clean shutdown and progress past failing bids.
- [x] 3.3 Test R4 from both threads using call_soon_threadsafe after commit. Simulate publication failure. Implement the auction-scoped SSE stream, disconnect cleanup and refresh signals for bids and XP.

## 4. Build the browser experience

- [x] 4.0 Adapt the React starter, remove the fixed API origin in App.tsx and add client/vite.config.ts for relative /api JSON and SSE requests.
- [x] 4.1 Implement V1–V2 with typed responses, starter user switching, card image and fallback, seller, grade, IDR amounts, history, bid controls and accessible feedback. Check event-only screen reader announcements, error alerts and reduced motion. Verify small and large screens.
- [x] 4.2 Test V3–V5 at 5,001, 5,000 and 0 ms plus a late extension and an ACTIVE response with the same deadline and 230 ms left. Implement clock synchronization, enlarged countdown and server-confirmed final state.
- [x] 4.3 Cover R1–R3 in two browser contexts with Playwright. Implement stream refresh, periodic reconciliation and reconnect handling. Check a delayed response, retained input, tab resume and cleanup.
- [x] 4.4 Run the [demo walkthrough](proposal.md#demo-walkthrough) on desktop and mobile. Check keyboard navigation, failed requests, XP feedback and the zero-bid close.

## 5. Verify and deliver

- [x] 5.1 Run backend tests, frontend type checks, lint, production build and browser checks. Add repeatable CI commands. Review the diff for data races, leaked identity, private paths and unnecessary dependencies.
- [x] 5.2 Finalize the [English README](../../../../README.md). Verify each setup, reset and test command from a clean checkout. Reconcile schema choices, concurrency, assumptions, limits and follow-up improvements with the implementation. Check the sanitized AI example against the actual decision and independently verified results.
- [x] 5.3 Repeat setup from a clean checkout and capture a demo.
- [x] 5.4 Reconcile all case IDs with actual test results, validate the change and archive it only after implementation and verification are complete.
