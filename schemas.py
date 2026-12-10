
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


class Entities(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    order_id: str | None

    product: str | None


class TriageResult(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    category: Literal[
        "order_status",
        "refund",
        "complaint",
        "question",
        "spam"
    ]

    urgency: Literal[
        "low",
        "normal",
        "high"
    ]

    entities: Entities

    suggested_reply: str = Field(
        min_length=1,
        max_length=1000,
        pattern=r"\S",
    )

    confidence: float = Field(
        ge=0.0,
        le=1.0
    )
