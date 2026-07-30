from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, model_validator


class ReportCreate(BaseModel):
    title: str = Field(
        default="Sales Performance Report",
        min_length=3,
        max_length=120,
    )
    start_date: date | None = None
    end_date: date | None = None
    max_attempts: int = Field(default=3, ge=1, le=5)
    simulate_failures: int = Field(default=0, ge=0, le=5)

    @model_validator(mode="after")
    def validate_date_range(self) -> "ReportCreate":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self
