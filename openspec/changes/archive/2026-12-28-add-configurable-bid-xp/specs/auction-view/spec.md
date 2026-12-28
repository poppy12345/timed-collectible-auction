## ADDED Requirements

### Requirement: Show the XP reward
The bid form SHALL show the XP per bid in force for a bidder who is not leading and SHALL update after a rule change without a page reload.

#### Scenario: V6 Reward follows the rule
- **GIVEN** the XP per bid is set to 25
- **WHEN** a bidder who is not leading views the auction
- **THEN** the form says a successful bid earns +25 XP
- **AND** with the rule at 0 the form says bids currently earn no XP
