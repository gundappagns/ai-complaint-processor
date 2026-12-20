"""Pydantic schemas: the contract between the LLM and the rest of the app."""

from __future__ import annotations

import re
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
_NULL_STRINGS = {"", "none", "null", "n/a", "na", "not provided", "not available", "unknown", "nil"}


class ComplaintCategory(str, Enum):
    BILLING = "Billing"
    REFUND = "Refund"
    PRODUCT_DEFECT = "Product Defect"
    DELIVERY = "Delivery"
    SERVICE_QUALITY = "Service Quality"
    TECHNICAL_ISSUE = "Technical Issue"
    OTHER = "Other"


class CaseStatus(str, Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    ESCALATED = "Escalated"
    NO_ACTION = "No Action Required"


def _to_bool(value):
    """Accept Yes/No style answers from the LLM and coerce them to bool."""
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"yes", "y", "true"}:
            return True
        if lowered in {"no", "n", "false"}:
            return False
    return value


class CaseExtraction(BaseModel):
    """Structured information extracted from one customer document."""

    customer_name: Optional[str] = Field(None, description="Full name of the customer, null if absent")
    email: Optional[str] = Field(None, description="Customer email address, null if absent")
    phone: Optional[str] = Field(None, description="Customer phone number, null if absent")
    complaint_category: ComplaintCategory = Field(..., description="Best-fitting complaint category")
    issue_description: str = Field(..., min_length=3, description="Concise description of the issue")
    resolution_provided: Optional[str] = Field(None, description="Resolution already provided, null if none")
    is_complaint: bool = Field(..., description="True if the document is a customer complaint")
    escalation_required: bool = Field(..., description="True if the case is escalated / needs escalation")
    supporting_document_available: bool = Field(
        ..., description="True if the document mentions attached/available supporting evidence"
    )
    case_status: CaseStatus = Field(..., description="Overall case status")

    @field_validator("customer_name", "phone", "resolution_provided", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if value is None:
            return None
        text = str(value).strip()
        return None if text.lower() in _NULL_STRINGS else text

    @field_validator("email", mode="before")
    @classmethod
    def _validate_email(cls, value):
        if value is None:
            return None
        text = str(value).strip()
        if text.lower() in _NULL_STRINGS:
            return None
        if not EMAIL_RE.match(text):
            raise ValueError(f"'{text}' is not a valid email address")
        return text

    @field_validator("is_complaint", "escalation_required", "supporting_document_available", mode="before")
    @classmethod
    def _coerce_bool(cls, value):
        return _to_bool(value)


class CustomerEmail(BaseModel):
    """Customer-facing response email."""

    subject: str = Field(..., min_length=3)
    body: str = Field(..., min_length=20)


class CaseSummary(BaseModel):
    """Internal management summary."""

    case_overview: str = Field(..., min_length=3)
    key_issue: str = Field(..., min_length=3)
    action_taken: str = Field(..., min_length=3)
    current_status: str = Field(..., min_length=3)
    recommended_next_action: str = Field(..., min_length=3)


class ProcessingResult(BaseModel):
    """Everything produced for a single document (success or failure)."""

    doc_id: str
    source_file: str
    status: str  # SUCCESS | PARTIAL | FAILED
    extraction: Optional[CaseExtraction] = None
    email: Optional[CustomerEmail] = None
    summary: Optional[CaseSummary] = None
    errors: list[str] = Field(default_factory=list)
    duration_seconds: float = 0.0
