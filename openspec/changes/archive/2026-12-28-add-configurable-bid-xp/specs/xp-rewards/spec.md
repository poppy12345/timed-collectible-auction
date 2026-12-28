## RENAMED Requirements

- FROM: `### Requirement: Award 10 XP independently`
- TO: `### Requirement: Award the configured XP independently`

## MODIFIED Requirements

### Requirement: Award the configured XP independently
Each accepted bid SHALL entitle its bidder to exactly the XP per bid in force when the bid was accepted, which is 10 XP unless an administrator has changed it. A later change SHALL NOT alter that amount. The response SHALL be independent of the worker completing the award.

#### Scenario: X1 Success followed by a higher bid
- **WHEN** two collectors each bid successfully and the worker catches up
- **THEN** both earn 10 XP including the bidder who was outbid
- **AND** an unsuccessful bid earns zero

#### Scenario: X2 Worker unavailable
- **GIVEN** the reward worker is paused or the XP update fails
- **WHEN** a valid bid commits
- **THEN** the bidder receives 201 while the recorded bid remains visible and the award remains pending
- **AND** a later successful retry after restart grants the missing 10 XP

#### Scenario: X3 Crash and duplicate delivery
- **WHEN** the XP update fails after inserting a receipt in the same transaction, then the bid is retried twice
- **THEN** the failed attempt rolls back both writes and the eventual net change is exactly 10 XP

#### Scenario: X4 Award storage fails
- **GIVEN** an injected failure on inserts into xp_awards
- **WHEN** a valid late bid commits and the worker attempts to issue the award
- **THEN** the bidder receives 201, the deadline is extended and the bid remains discoverable without a receipt
- **AND** recovery grants 10 XP exactly once without replaying the bid

#### Scenario: X5 Rule changes while an award is pending
- **GIVEN** the worker is paused and user_1 has a bid accepted under the 10 XP rule
- **WHEN** an administrator sets 25 XP and user_2 then bids successfully
- **THEN** once the worker catches up, user_1 gains 10 XP and user_2 gains 25 XP

#### Scenario: X6 Bid waits for the write lock during a change
- **GIVEN** a bid is waiting for the write lock held by a change to 25 XP
- **WHEN** the change commits and the bid is then accepted
- **THEN** the bid earns 25 XP
