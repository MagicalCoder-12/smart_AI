"""Request bodies. Responses are plain dicts built from the extraction JSON."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    actor: str = "clerk"
    note: str = ""
    # Partial patch, e.g. {"vendor": {"value": "..."}, "line_items": [...]}
    fields: dict[str, Any] = Field(default_factory=dict)


class ApproveRequest(ReviewRequest):
    force: bool = False  # override a "needs review" verdict; the override is audited


class KnownPaidRequest(BaseModel):
    vendor: str
    invoice_number: str
    total: float
    invoice_date: str
    source: str = "council paid-invoice register"
