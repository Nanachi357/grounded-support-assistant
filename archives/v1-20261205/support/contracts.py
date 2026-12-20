from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

Action = Literal["offer_review", "ask_order_id", "refer_to_operator", "none", "check_tracking", "wait_until_promised", "confirm_receipt"]
Status = Literal["in_transit", "processing", "delivered"]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["answered", "clarify", "handoff"]
    answer: str = Field(min_length=1, max_length=2000)
    order_status: Status | None
    next_action: Action
    sources: list[str] = Field(max_length=4)


class OrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(pattern=r"^ORD-[0-9]{1,10}$")


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=200)


TOOLS = [
    {"type": "function", "function": {"name": name, "description": description, "parameters": args.model_json_schema()}}
    for name, description, args in [
        ("get_order", "Read an order in the current demo session. No tenant argument is accepted.", OrderArgs),
        ("search_policy", "Search policy snippets by keywords; returns up to three versioned rules with allowed actions.", SearchArgs),
    ]
]
