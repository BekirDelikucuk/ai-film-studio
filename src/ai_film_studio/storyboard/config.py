"""Typed configuration for the local storyboard engine."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

OutputTokens = Annotated[int, Field(ge=1, le=1024)]
Temperature = Annotated[float, Field(ge=0, le=1)]


class StoryboardSettings(BaseModel):
    """Validated local model settings and execution budgets."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        revalidate_instances="always",
        allow_inf_nan=False,
        validate_default=True,
    )

    endpoint: Literal["http://127.0.0.1:11434"] = "http://127.0.0.1:11434"
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = (
        "llama3.2:latest"
    )
    model_digest: str = Field(
        default="a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    num_ctx: int = Field(default=4096, ge=4096, le=4096)
    context_safety_margin: int = Field(default=512, gt=0)
    outline_temperature: Temperature = 0.7
    structured_temperature: Temperature = 0.2
    outline_num_predict: OutputTokens = 1024
    screenplay_num_predict: OutputTokens = 1024
    visual_num_predict: OutputTokens = 512
    seed: int = Field(default=42, ge=0, le=2147483647)
    keep_alive_seconds: int = Field(default=120, ge=0, le=120)
    parallel_requests: int = Field(default=1, ge=1, le=1)
    max_attempts: int = Field(default=3, ge=1, le=3)

    connect_timeout_seconds: float = Field(default=10.0, gt=0, le=10)
    read_timeout_seconds: float = Field(default=120.0, gt=0, le=120)
    write_timeout_seconds: float = Field(default=30.0, gt=0, le=30)
    pool_timeout_seconds: float = Field(default=10.0, gt=0, le=10)
    request_deadline_seconds: float = Field(default=180.0, gt=0, le=180)
    discovery_deadline_seconds: float = Field(default=30.0, gt=0, le=30)
    unload_deadline_seconds: float = Field(default=30.0, gt=0, le=30)
    execution_deadline_seconds: float = Field(default=1800.0, gt=0, le=1800)
    cleanup_budget_seconds: float = Field(default=30.0, gt=0, le=30)

    @model_validator(mode="after")
    def validate_context_capacity(self) -> Self:
        largest_output = max(
            self.outline_num_predict,
            self.screenplay_num_predict,
            self.visual_num_predict,
        )
        if self.context_safety_margin + largest_output >= self.num_ctx:
            raise ValueError("Context must reserve space for input after output and safety margin.")
        return self
