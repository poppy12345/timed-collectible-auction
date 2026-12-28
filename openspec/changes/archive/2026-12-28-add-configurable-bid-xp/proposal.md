# Configurable XP per bid

## Why

Every accepted bid earns a hardcoded 10 XP, so the team cannot run a promotion or pause rewards without a release. A reward change affects every collector, so each change needs a record of who made it, when and why.

## What Changes

- Add a seeded demo administrator and `GET` and `PUT /api/admin/xp-rule` to read and change the XP earned per accepted bid. The value is a whole number from 0 to 1,000. The default is 10.
- Append every change to an audit trail that records the new and previous values, the administrator, the reason and the time. Entries cannot be edited or deleted.
- Link each accepted bid to the audit entry in force, which fixes its reward and shows who set it and why. Bids accepted after a change earn the new value. Earlier bids keep their value, even if the award is still pending.
- Report the current value as `xp_per_bid` in the auction snapshot. Refresh open pages after a change and replace the client's hardcoded "+10 XP".
- **BREAKING** for local demo data: the schema gains tables and a bid column. Rerun the seed, which now drops and recreates the tables.

### User stories and scope

| As a… I want to… | How a reviewer can tell it works | Acceptance cases |
| --- | --- | --- |
| Administrator: change the XP for each accepted bid | A PUT returns the new value and the next accepted bid earns it | A1–A4, X5–X6 |
| Administrator: see who changed the reward, when and why | A GET lists every change newest first with its previous value, and each bid leads to the change that set its reward | A5–A8 |
| Collector: know what a successful bid earns | The bid form shows the current value and updates without a reload | V6, R5 |
| Collector: keep XP I have already earned | A pending award keeps the value from when its bid was accepted | X1–X5 |

### Demo walkthrough

1. Seed the demo and open the auction. The bid form offers +10 XP per successful bid.
2. As `admin_1`, set 25 XP with a reason. The open page shows +25 XP without a reload.
3. Place a bid. After the next worker poll, the bidder's XP rises by 25.
4. Read the rule. The trail lists the 25 XP change above the seeded 10 XP entry.

## Capabilities

### New Capabilities

- `xp-administration` — [Change the XP per bid and audit every change](specs/xp-administration/spec.md)

### Modified Capabilities

- `xp-rewards` — [Award the value in force when a bid is accepted](specs/xp-rewards/spec.md)
- `realtime-updates` — [Refresh open pages after a rule change](specs/realtime-updates/spec.md)
- `auction-view` — [Show the configured reward](specs/auction-view/spec.md)

## Impact

- Backend: schema and seed, snapshot, bid path, XP worker, event hub, error handling and a new admin module. No new dependencies.
- API: adds two `/api/admin` operations and a snapshot field. Existing bid responses and error codes are unchanged.
- Client: snapshot type and bid form copy.
- Operations: `admin_id` is a caller-selected demo identity like `user_id`, not authentication. Keep the demo local. The seed resets the audit trail along with bids and users.

Read the [technical design](design.md) for storage, the HTTP contract and alternatives, then the [task list](tasks.md) for the implementation order.
