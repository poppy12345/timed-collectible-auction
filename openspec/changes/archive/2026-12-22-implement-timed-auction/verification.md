# Verification evidence

Run on 2026-12-22 in a temporary source snapshot, not a Git checkout.
The snapshot excluded ignored files and used uv sync --locked and npm ci.
Python 3.13.2, Node 20.18.3 and installed Chrome were used.

- Backend: pytest 37 passed; Ruff check and format check passed.
- Client: Vitest 2 passed; typecheck and production build passed.
- Browser: Playwright with Chrome 5 passed, including desktop and mobile.

A second run restored the 44 non-ignored files from a temporary Git index
into a new directory and repeated the locked install and seed, backend
tests and Ruff, client tests and build, and Chrome browser tests. Results:
37 backend, 2 client and 5 browser tests passed. No commit was made;
this index checkout is not a clone of a final project commit.

## Clean clone
A local --no-local clone of commit aa249b0 was checked out clean. Following the README with an isolated SQLite database, uv sync --locked and npm ci completed; pytest 37, Ruff check and format, Vitest 2, typecheck, production build and Chrome Playwright 5 all passed. The API and Vite returned HTTP 200. In Chrome, a Rp 950,000 bid was accepted and the selected user went from 120 to 130 XP. The clone remained clean; the original database was not used.

## Case evidence
Paths below are relative to the repository root. Browser deadline tests use
a controlled test server; they are not a five-minute manual walkthrough.

- V1: seeded auction and image fallback: backend/tests/test_auction.py
  test_seeded_auction; client/e2e/auction.spec.ts failed-stream test.
- V2: two-bidder and stale-update browser tests in client/e2e/auction.spec.ts.
- V3: two-bidder browser test covers urgent state and extension on mobile and desktop.
- V4: empty-auction same-deadline ACTIVE response browser test.
- V5: missed-extension-at-local-zero browser test.

- B1-B3: test_opening_and_minimum_increment, test_reject_unknown_ids,
  test_amount_must_be_a_positive_bounded_integer and test_expiry.
- B4-B5: test_equal_race, test_burst_has_one_acceptance and test_unequal_race.
- B6-B8: test_leader_cannot_self_extend, test_documented_errors_and_malformed_body,
  test_lock_timeout_is_not_a_price_conflict, test_snapshot_keeps_original_view_during_late_bid,
  test_bid_waiting_for_lock_rechecks_deadline and test_expiry.
  All B tests are in backend/tests/test_auction.py.

- E1-E3: test_extension_boundaries, test_repeated_extensions_use_updated_deadline,
  test_leader_cannot_self_extend and test_failed_extension_rolls_back_bid_and_sanitizes_error
  in backend/tests/test_auction.py.
- X1-X4: worker restart and reward failure/retry tests in backend/tests/test_rewards.py;
  test_bid_acceptance_does_not_need_reward_storage in test_auction.py.
- R1-R3: two-bidder, stale-update, failed-stream and missed-extension browser tests.
- R4: stream, shutdown race and rollback tests in backend/tests/test_events.py.

## Manual walkthrough
A five-minute auction was exercised on desktop and mobile in the temporary
source snapshot with an isolated SQLite database. Two demo users bid
Rp 1,000,000 and Rp 1,050,000; the latter was submitted by keyboard with
about four seconds remaining and extended the deadline by 30 seconds.
Both windows eventually showed Ended; the winner saw the winning bid and
the users gained 20 XP in total. A disconnected bid failed without adding
history, retained its draft, and succeeded after reconnecting. A separate
isolated zero-bid auction ended with no winning bid and empty history.
Equal simultaneous bids were checked by the automated race test.

## OpenSpec validation
`openspec validate --all --strict --no-interactive` passed (1 change, 0 failed) with OpenSpec 2.4.2 and temporary Node.js 22.20.0. This validates the change before archive. The change was archived as 2026-12-22-implement-timed-auction; after replacing the generated Purpose placeholders, strict validation passed for all 5 main specs.

## Dependency follow-up (2026-12-22)

A full npm audit of the original lockfile reported 1 moderate and 2 critical development-tool findings (Vitest/mocker and tinypool); npm audit --omit=dev reported zero. Vitest was then pinned to 4.1.12. In a temporary clone of e486f55 with Node 20.18.3 and Vite 6.4.6, npm audit reported 0 vulnerabilities; Vitest passed 2 tests, typecheck and build passed, and Chrome Playwright passed 5 tests. A subsequent npm ci from the new lockfile succeeded with 0 vulnerabilities, and Vitest and the build passed again. The browser tests were run before that clean reinstall against the same lockfile.
