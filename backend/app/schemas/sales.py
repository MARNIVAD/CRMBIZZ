"""Schema of the sales CSV upload result."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RowIssue(BaseModel):
    """Why one CSV row was skipped."""

    line: int = Field(description="Line number in the file (the header is line 1)")
    reason: str


class SalesUploadResult(BaseModel):
    """Summary of a sales CSV import.

    ``processed`` counts every data row read (``processed == matched + skipped``);
    ``matched`` rows became ReturnEvents; everything else is ``skipped``.
    """

    processed: int
    matched: int
    skipped: int
    total_revenue: float = Field(description="Sum of check_amount of the created ReturnEvents")
    skipped_reasons: dict[str, int] = Field(default_factory=dict, description="Skipped rows grouped by reason")
    issues: list[RowIssue] = Field(default_factory=list, description="First skipped rows with their reason (capped)")
