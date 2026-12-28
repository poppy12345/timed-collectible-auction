# Implementation checklist

Each group starts with observable behavior. Run the smallest relevant test before implementation, record the failure, implement the change, then rerun and refactor. Case IDs refer to the [acceptance scenarios](proposal.md#user-stories-and-scope). Check a box only after verifying its result.

## 1. Store the rule and fix each bid's reward

- [x] 1.1 Expect `xp_per_bid` 10 in the seeded snapshot and add a test that reseeds a database with the previous schema and then accepts a bid. Record the failures. Add `admins`, `xp_rule_changes` with append-only triggers and `bids.xp_reward` as in the [design](design.md). Make the seed drop and recreate tables and seed `admin_1` and the 10 XP rule. Report the rule in the snapshot and copy it into `bids.xp_reward` inside the bid transaction. Verify that the existing reset test still matches a fresh seed.
- [x] 1.2 Write X5 and X6 in `backend/tests/test_rewards.py`, committing rule rows directly in SQL. Hold the write lock in X6 while the bid waits. Record the failures. Make the worker add `bids.xp_reward` instead of 10. Verify X1–X6 and that the bid path still never touches `xp_awards`.
- [x] 1.3 Update the README schema diagram, seed notes and the XP work item description. Verify with backend tests, Ruff check and Ruff format check.

## 2. Change and audit the rule

- [x] 2.1 Write A1–A5 in `backend/tests/test_admin.py`, including the OpenAPI error models for PUT and a reseed that restores the default rule. Record the failures. Add the contracts, `backend/app/admin.py`, GET and PUT `/api/admin/xp-rule` and INVALID_XP_RULE validation. Verify that bid validation errors are unchanged.
- [x] 2.2 Write A6 with simultaneous changes to different values and A7 with an injected insert failure. Assert that direct UPDATE and DELETE on the trail fail. Verify that each change is recorded once in commit order and that a failure commits nothing.
- [x] 2.3 Document the administrator, curl examples, the rule in the rules table and the improvement list in the README. Verify the documented commands against a temporary server and database.

## 3. Refresh open pages

- [x] 3.1 Write R5 in `backend/tests/test_events.py`. A committed change signals streams for every auction, while a 403 and an unchanged value send nothing. Record the failure. Add `notify_all` and call it only after a committed change. Verify the existing stream tests.
- [x] 3.2 Extend `client/e2e/auction.spec.ts` for V6 and R5. The page shows +10 XP, a change to 25 updates the open page without a reload and the next bid earns 25 XP. Record the failure. Add `xp_per_bid` to the client snapshot type and show it in the bid form, including the 0 XP message. Verify client tests, typecheck, build and browser tests.

## 4. Verify and deliver

- [x] 4.1 Run all backend and client checks. Reseed a temporary copy of a database created before this change and place a bid. Review the diff for unrelated changes, leaked identities and private paths.
- [x] 4.2 Record the results and map every case ID to a test in `verification.md`. Run `openspec validate add-configurable-bid-xp --strict`.

## 5. Link each bid to its rule change

Review replaced the `bids.xp_reward` copy from 1.1 and 1.2 with a reference, because a copied value cannot show which change set a bid's reward when values repeat.

- [x] 5.1 Write A8 in `backend/tests/test_admin.py`. Bids accepted under the seeded rule, a change to 25 and a change back to 10 each reference their own change, and the worker adds that change's value. Rebuild the previous schema explicitly in the reseed upgrade test, because SQLite cannot drop a foreign key column. Record the failure. Replace `bids.xp_reward` with `bids.xp_rule_change_id`, store the newest change's ID in the bid transaction and make the worker join the change. Verify X1–X6 and A1–A8.
- [x] 5.2 Update the README schema diagram and the XP work item description. Rerun all checks, the upgrade check and the README walkthrough. Update `verification.md` and run `openspec validate add-configurable-bid-xp --strict`.

## Workflow follow-up

- Archive the change with `openspec archive add-configurable-bid-xp` after review.
- Replace the 10 XP wording in the `xp-rewards` Purpose, which the archive does not update, then run `openspec validate --all --strict`.
