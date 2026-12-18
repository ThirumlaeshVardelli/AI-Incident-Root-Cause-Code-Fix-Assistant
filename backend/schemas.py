from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Input(BaseModel):
    model_config = ConfigDict(
        str_max_length=32000, str_strip_whitespace=True, extra="forbid"
    )
    title: str = Field(min_length=1, max_length=150)
    description: str = ""
    service: str = Field(min_length=1, max_length=100)
    severity: Literal["Low", "Medium", "High", "Critical"] = "High"
    logs: str = ""
    error: str = ""
    trace: str = ""
    expected: str = ""
    observed: str = ""
    language: str = "Python"
    url: str = Field(
        default="",
        pattern=r"^(|https://github\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_][a-zA-Z0-9_.-]*)$",
        max_length=220,
    )
    branch: str = Field(default="main", pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,99}$")
    live: bool = False

    @field_validator("branch")
    @classmethod
    def check_branch(cls, value):
        if (
            ".." in value
            or value.endswith(".")
            or any(
                not s or s.startswith(".") or s.endswith(".lock")
                for s in value.split("/")
            )
        ):
            raise ValueError("Invalid Git branch")
        return value


class Cause(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sufficient: bool
    line: int = Field(ge=0)
    explanation: str = Field(min_length=1)
    functions: list[str]
    affected: list[str]
    alternatives: list[str]
    missing: list[str]
    confidence: float | None = Field(ge=0, le=1)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    old: str = Field(min_length=1, max_length=1800)
    new: str = Field(max_length=2000)
    reason: str
    expected: str
    risks: str
