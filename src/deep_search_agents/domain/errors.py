"""Structured errors shared by domain and integration boundaries."""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping


class ErrorCode(str, Enum):
    """Stable categories for errors returned across component boundaries."""

    CONTRACT = "contract_error"
    PROVIDER = "provider_error"
    SERIALIZATION = "serialization_error"
    VALIDATION = "validation_error"


class DeepSearchError(Exception):
    """Base exception carrying machine-readable and human-readable details."""

    code = ErrorCode.CONTRACT

    def __init__(self, message: str, *, details: Mapping[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.details = dict(details or {})

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-ready representation of the error."""

        return {
            "code": self.code.value,
            "message": self.message,
            "details": dict(sorted(self.details.items())),
        }


class ValidationError(DeepSearchError):
    """Raised when a domain model contains invalid input."""

    code = ErrorCode.VALIDATION

    def __init__(self, field: str, message: str, *, value: Any = None):
        # Do not echo arbitrary invalid values: callers may pass credentials or
        # other sensitive input while constructing a model.
        super().__init__(message, details={"field": field})


class ProviderError(DeepSearchError):
    """Structured failure from a replaceable external provider."""

    code = ErrorCode.PROVIDER

    def __init__(self, provider: str, message: str, *, retryable: bool = False):
        super().__init__(message, details={"provider": provider, "retryable": retryable})
