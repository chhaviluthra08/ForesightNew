"""Pydantic schemas for business profile onboarding and management."""

from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

ReportingFrequency = Literal["daily", "weekly", "monthly", "quarterly"]
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class BusinessCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    industry: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=120)
    currency: str = Field(..., min_length=3, max_length=3)
    business_size: str | None = Field(default=None, max_length=40)
    reporting_frequency: ReportingFrequency = "monthly"

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Business name cannot be blank.")
        return stripped

    @field_validator("currency")
    @classmethod
    def currency_must_be_iso(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not _CURRENCY_RE.match(normalized):
            raise ValueError("Currency must be a 3-letter ISO code (e.g. USD, INR).")
        return normalized

    @field_validator("industry", "location", "business_size")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    industry: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=120)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    business_size: str | None = Field(default=None, max_length=40)
    reporting_frequency: ReportingFrequency | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Business name cannot be blank.")
        return stripped

    @field_validator("currency")
    @classmethod
    def currency_must_be_iso(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not _CURRENCY_RE.match(normalized):
            raise ValueError("Currency must be a 3-letter ISO code (e.g. USD, INR).")
        return normalized

    @field_validator("industry", "location", "business_size")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)


class BusinessResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    industry: str | None = None
    location: str | None = None
    currency: str | None = None
    business_size: str | None = None
    reporting_frequency: str | None = None
    created_at: datetime
    updated_at: datetime
