from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

from models.schemas import TriageResult


class ClassifyRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    customer_id: str | None = Field(default=None, max_length=128)

    message: str = Field(
        description="Customer support message",
        examples=["Mera order 4471 kaha hai?"]
    )


class ClassifyResponse(TriageResult):

    cost_inr: float | None = Field(ge=0)

    latency_seconds: float = Field(ge=0)

    model_name: str

    input_tokens: int = Field(ge=0)

    output_tokens: int = Field(ge=0)

    total_tokens: int = Field(ge=0)

    needs_review: bool = False
    usage_complete: bool = True
    cache_hit: bool = False


class HealthResponse(BaseModel):

    status: str

    service: str


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    messages: list[str]


class BatchItemResult(BaseModel):
    index: int
    message: str
    status: Literal["success", "error"]
    result: ClassifyResponse | None = None
    error: str | None = None
    cost_inr: float | None = None


class BatchResponse(BaseModel):
    total_messages: int
    successful: int
    failed: int
    results: list[BatchItemResult]
    total_cost_inr: float | None
    total_latency_seconds: float
