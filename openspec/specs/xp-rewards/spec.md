# xp-rewards Specification

## Purpose

Award 10 XP for each accepted bid independently and recover reliably from failures.

## Requirements

### Requirement: Award 10 XP independently
Each accepted bid SHALL entitle its bidder to exactly 10 XP. The response SHALL be independent of the worker completing the award.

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
