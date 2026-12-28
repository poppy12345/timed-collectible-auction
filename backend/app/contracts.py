from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MAX_BID = 1_000_000_000_000
MAX_XP_PER_BID = 1_000
MAX_REASON_LENGTH = 200


class BidRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(min_length=1)
    amount: int = Field(strict=True, gt=0, le=MAX_BID)


class Bid(BaseModel):
    id: int
    user_id: str
    amount: int
    accepted_at: str


class Winner(BaseModel):
    user_id: str
    username: str


class User(BaseModel):
    id: str
    username: str
    xp: int


class Auction(BaseModel):
    id: str
    title: str
    image_url: str
    grade: str
    seller_name: str
    starting_price: int
    min_increment: int
    current_bid: int | None
    minimum_next_bid: int | None
    ends_at: str
    status: Literal["ACTIVE", "ENDED"]
    outcome: Literal["SOLD", "UNSOLD"] | None
    winner: Winner | None


class Snapshot(BaseModel):
    server_time: str
    auction: Auction
    bids: list[Bid]
    users: list[User]
    xp_per_bid: int


class Accepted(BaseModel):
    bid: Bid
    current_bid: int
    minimum_next_bid: int | None
    ends_at: str
    extended_by_seconds: int


class XpRuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_id: str = Field(min_length=1)
    xp_per_bid: int = Field(strict=True, ge=0, le=MAX_XP_PER_BID)
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REASON_LENGTH)
    ]


class Admin(BaseModel):
    admin_id: str
    username: str


class XpRuleChange(BaseModel):
    id: int
    xp_per_bid: int
    previous_xp_per_bid: int | None
    changed_by: Admin | None
    reason: str
    changed_at: str


class XpRule(BaseModel):
    xp_per_bid: int
    changes: list[XpRuleChange]


class ErrorDetail(BaseModel):
    code: str
    message: str
    field: str | None
    current_bid: int | None = None
    minimum_next_bid: int | None = None
    ends_at: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class AuctionError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None, **details):
        super().__init__(message)
        self.status = status
        self.error = dict(code=code, message=message, field=field, **details)
