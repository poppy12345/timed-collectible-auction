# Verification evidence

Run on 2026-12-28, after group 5, in the working tree with Python 3.13.2, uv 0.13.0,
SQLite 3.47.1, Node 20.18.3, Playwright 1.66.1 and installed Chrome 159.

- Backend: pytest 64 passed (37 before this change); Ruff check and format check passed.
- Client: Vitest 2 passed; typecheck and production build passed.
- Browser: Playwright with Chrome 6 passed (5 before this change).

A second run copied the 60 non-ignored files into a temporary directory and
repeated uv sync --locked and npm ci. Results: 64 backend, 2 client and
6 browser tests passed, Ruff and the build passed and npm audit reported
0 vulnerabilities. No commit was made.

## Test-first evidence
Each task's tests were written before the code and failed for the expected reason.

- 1.1: the snapshot had no `xp_per_bid` and the seed had no `xp_rule_changes` table.
- 1.2: X5 ended at [130, 350] XP instead of [130, 365]; X6 ended at [130, 340] instead of [145, 340].
- 2.1: all 18 administrator tests returned 404 before the routes existed.
- 2.2: A6, A7 and the append-only tests passed at once, because 1.1 and 2.1 had added
  the triggers and the write transaction. Two mutations showed that the tests guard them.
  With a deferred BEGIN in `change_rule`, A6 failed with 500 and 503 responses while the
  other 21 administrator tests passed. Without the trigger RAISE, both append-only tests failed.
- 3.1: R5 timed out waiting for the first signal. A mutation that signalled even when the
  value was unchanged failed the no-signal check.
- 3.2: the browser test failed because the form still said "Earn +10 XP per successful bid"
  after the change to 0.
- 5.1: A8 failed with "no such column: b.xp_rule_change_id". The rewritten upgrade test passed
  before and after, because it builds the previous schema itself. Two mutations showed that the
  tests guard the link. When the worker added the rule in force instead of the linked change,
  A8 and X5 failed. When every bid linked to the seeded change, A8, X5 and X6 failed.

## Compatibility
- Bid validation: 11 invalid or malformed bid bodies returned identical 422 responses
  before and after the change.
- Upgrade: a copy of a local demo database created before this change (no rule tables,
  no `xp_rule_change_id` column, 2 bids) was reseeded with the README command. The new tables,
  the column with its foreign key and the seeded rule were present. The original file's
  checksum was unchanged.
- README: the documented commands then ran against a temporary server on that copy, on port 8000.
  The bid pair returned 201 and 409 and the bidder reached 130 XP. The rule read 10 with the
  seeded entry. PUT 25 returned 200 with previous value 10 and admin_1. A later bid by
  poke_hunter_id earned 25 XP (340 to 365). Repeating 25 added no entry. user_1 received
  403 ADMIN_REQUIRED, and -1 and 1,001 received 422 INVALID_XP_RULE. The first bid
  referenced the seeded entry and the later bid referenced the change by admin_1.
- Diagrams: the Mermaid diagrams in the README and the design parsed with Mermaid and jsdom
  in a temporary directory, and a deliberately broken diagram failed.
- Diff review: no unrelated changes, personal identities, private paths or secrets.

## Case evidence
Backend tests are in backend/tests. The browser test is "an XP rule change reaches
the open page and the next bid" in client/e2e/auction.spec.ts.

- A1: test_administrator_raises_reward in test_admin.py.
- A2: test_invalid_change_is_rejected (11 cases), test_boundaries_are_accepted_and_reason_is_trimmed
  and test_documented_errors_and_malformed_body in test_admin.py.
- A3: test_only_an_administrator_can_change_the_reward in test_admin.py.
- A4: test_value_in_force_adds_no_entry in test_admin.py.
- A5: test_audit_trail_lists_every_change_newest_first, including the reseed, and
  test_audit_entries_cannot_be_edited_or_deleted in test_admin.py.
- A6: test_concurrent_changes_are_recorded_once_in_commit_order in test_admin.py.
- A7: test_failed_audit_write_changes_nothing in test_admin.py.
- A8: test_each_bid_references_the_change_in_force in test_admin.py.
- X1-X4: the existing reward tests in test_rewards.py and
  test_bid_acceptance_does_not_need_reward_storage in test_auction.py, now using the seeded rule.
- X5: test_pending_award_keeps_rule_from_acceptance in test_rewards.py.
- X6: test_bid_waiting_for_rule_change_earns_new_value in test_rewards.py.
- R1-R4: the existing browser tests and stream tests, unchanged.
- R5: test_rule_change_signals_every_auction_once_committed in test_events.py, and the
  browser test, which sees each change within 5 seconds, before the 15-second fallback poll.
- V6: the browser test shows +10 XP, the no-XP message at 0 and +25 XP without a reload,
  then 145 XP after the next bid.
- Reseed: test_reset_demo and test_reseed_upgrades_previous_schema in test_auction.py.

## OpenSpec validation
`openspec validate add-configurable-bid-xp --strict --no-interactive` passed with
OpenSpec 2.4.2 and temporary Node.js 22.20.0. The change was archived as
2026-12-28-add-configurable-bid-xp; after replacing the 10 XP wording in the `xp-rewards`
Purpose, `openspec validate --all --strict --no-interactive` passed for all 6 main specs.
