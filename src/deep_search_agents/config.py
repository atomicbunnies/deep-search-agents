"""Runtime configuration with safe defaults and secret redaction."""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Mapping


class ConfigurationError(ValueError):
    """Actionable configuration failure without exposing input values."""

    def __init__(self, message: str, *, field_name: str | None = None):
        super().__init__(message)
        self.message = message
        self.field_name = field_name

    def as_dict(self) -> dict[str, str]:
        """Return safe structured details for callers or logs."""

        details = {"code": "configuration_error", "message": self.message}
        if self.field_name:
            details["field"] = self.field_name
        return details


def _text(environ: Mapping[str, str], name: str, default: str) -> str:
    value = _environment_value(environ, name, default)
    if not value:
        raise ConfigurationError(f"{name} must not be empty", field_name=name)
    return value


def _environment_value(environ: Mapping[str, str], name: str, default: str) -> str:
    value = environ.get(name, default)
    if not isinstance(value, str):
        raise ConfigurationError(f"{name} must be text", field_name=name)
    return value.strip()


def _secret(environ: Mapping[str, str], name: str) -> str | None:
    value = environ.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigurationError(f"{name} must be text when provided", field_name=name)
    return value.strip() or None


def _integer(environ: Mapping[str, str], name: str, default: int) -> int:
    raw = _environment_value(environ, name, str(default))
    try:
        value = int(raw)
    except (TypeError, ValueError) as error:
        raise ConfigurationError(
            f"{name} must be a positive integer", field_name=name
        ) from error
    if value <= 0:
        raise ConfigurationError(f"{name} must be a positive integer", field_name=name)
    return value


def _seconds(environ: Mapping[str, str], name: str, default: float) -> float:
    raw = _environment_value(environ, name, str(default))
    try:
        value = float(raw)
    except (TypeError, ValueError) as error:
        raise ConfigurationError(
            f"{name} must be a positive number of seconds", field_name=name
        ) from error
    if not math.isfinite(value) or value <= 0:
        raise ConfigurationError(
            f"{name} must be a positive number of seconds", field_name=name
        )
    return value


@dataclass
class RequestBudget:
    """Enforce per-run request and elapsed-time limits at provider boundaries."""

    max_requests: int
    timeout_seconds: float
    clock: Callable[[], float] = field(default=time.monotonic, repr=False, compare=False)
    _started_at: float = field(init=False, repr=False)
    _requests_used: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if isinstance(self.max_requests, bool) or not isinstance(self.max_requests, int) or self.max_requests <= 0:
            raise ConfigurationError("MAX_REQUESTS must be a positive integer", field_name="MAX_REQUESTS")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
        ):
            raise ConfigurationError(
                "REQUEST_TIMEOUT_SECONDS must be positive",
                field_name="REQUEST_TIMEOUT_SECONDS",
            )
        self._started_at = self.clock()

    @property
    def requests_used(self) -> int:
        return self._requests_used

    @property
    def remaining_timeout_seconds(self) -> float:
        return max(0.0, self.timeout_seconds - (self.clock() - self._started_at))

    def begin_request(self) -> float:
        """Authorize one request and return its remaining timeout budget."""

        if self.remaining_timeout_seconds <= 0:
            raise ConfigurationError(
                "request timeout budget has been exhausted",
                field_name="REQUEST_TIMEOUT_SECONDS",
            )
        if self._requests_used >= self.max_requests:
            raise ConfigurationError(
                "maximum request limit has been reached",
                field_name="MAX_REQUESTS",
            )
        self._requests_used += 1
        return self.remaining_timeout_seconds


@dataclass(frozen=True)
class AppConfig:
    """Validated application settings.

    The local provider defaults intentionally require no credentials. Secret
    fields are excluded from ``repr`` and ``to_safe_dict``.
    """

    app_env: str = "development"
    search_provider: str = "local"
    model_provider: str = "local"
    model_name: str = "local"
    request_timeout_seconds: float = 10.0
    model_timeout_seconds: float = 120.0
    max_requests: int = 20
    max_results_per_query: int = 10
    max_response_bytes: int = 1_000_000
    storage_path: str = ".deep_search_runs"
    search_api_key: str | None = field(default=None, repr=False, compare=False)
    model_api_key: str | None = field(default=None, repr=False, compare=False)

    VALID_ENVIRONMENTS = frozenset({"development", "test", "production"})
    LOCAL_PROVIDER = "local"
    DEVELOPMENT_KEYLESS_SEARCH_PROVIDERS = frozenset({"tavily"})

    def __post_init__(self) -> None:
        for name in (
            "app_env",
            "search_provider",
            "model_provider",
            "model_name",
            "storage_path",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ConfigurationError(f"{name} must not be empty", field_name=name)
            object.__setattr__(self, name, value.strip())

        if self.app_env not in self.VALID_ENVIRONMENTS:
            allowed = ", ".join(sorted(self.VALID_ENVIRONMENTS))
            raise ConfigurationError(
                f"APP_ENV must be one of: {allowed}", field_name="APP_ENV"
            )
        if (
            isinstance(self.request_timeout_seconds, bool)
            or not isinstance(self.request_timeout_seconds, (int, float))
            or not math.isfinite(self.request_timeout_seconds)
            or self.request_timeout_seconds <= 0
        ):
            raise ConfigurationError(
                "REQUEST_TIMEOUT_SECONDS must be positive",
                field_name="REQUEST_TIMEOUT_SECONDS",
            )
        if (
            isinstance(self.model_timeout_seconds, bool)
            or not isinstance(self.model_timeout_seconds, (int, float))
            or not math.isfinite(self.model_timeout_seconds)
            or self.model_timeout_seconds <= 0
        ):
            raise ConfigurationError(
                "MODEL_TIMEOUT_SECONDS must be positive",
                field_name="MODEL_TIMEOUT_SECONDS",
            )
        for name, value in (
            ("MAX_REQUESTS", self.max_requests),
            ("MAX_RESULTS_PER_QUERY", self.max_results_per_query),
            ("MAX_RESPONSE_BYTES", self.max_response_bytes),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ConfigurationError(f"{name} must be a positive integer", field_name=name)

        for name, value in (
            ("SEARCH_API_KEY", self.search_api_key),
            ("MODEL_API_KEY", self.model_api_key),
        ):
            if value is not None and not isinstance(value, str):
                raise ConfigurationError(f"{name} must be text when provided", field_name=name)
            if isinstance(value, str):
                object.__setattr__(self, name.lower(), value.strip() or None)

        keyless_development_search = (
            self.app_env != "production"
            and self.search_provider in self.DEVELOPMENT_KEYLESS_SEARCH_PROVIDERS
        )
        if (
            self.search_provider != self.LOCAL_PROVIDER
            and not self.search_api_key
            and not keyless_development_search
        ):
            raise ConfigurationError(
                f"SEARCH_API_KEY is required when SEARCH_PROVIDER is {self.search_provider!r}",
                field_name="SEARCH_API_KEY",
            )
        if self.model_provider != self.LOCAL_PROVIDER and not self.model_api_key:
            raise ConfigurationError(
                f"MODEL_API_KEY is required when MODEL_PROVIDER is {self.model_provider!r}",
                field_name="MODEL_API_KEY",
            )
        if self.app_env == "production":
            if self.search_provider == self.LOCAL_PROVIDER:
                raise ConfigurationError(
                    "production requires a non-local SEARCH_PROVIDER",
                    field_name="SEARCH_PROVIDER",
                )
            if self.model_provider == self.LOCAL_PROVIDER:
                raise ConfigurationError(
                    "production requires a non-local MODEL_PROVIDER",
                    field_name="MODEL_PROVIDER",
                )
            if self.search_provider == "tavily" and not self.search_api_key:
                raise ConfigurationError(
                    "production Tavily search requires SEARCH_API_KEY",
                    field_name="SEARCH_API_KEY",
                )

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "AppConfig":
        """Build validated settings from environment variables."""

        values = os.environ if environ is None else environ
        return cls(
            app_env=_text(values, "APP_ENV", "development"),
            search_provider=_text(values, "SEARCH_PROVIDER", cls.LOCAL_PROVIDER),
            model_provider=_text(values, "MODEL_PROVIDER", cls.LOCAL_PROVIDER),
            model_name=_text(values, "MODEL_NAME", cls.LOCAL_PROVIDER),
            request_timeout_seconds=_seconds(values, "REQUEST_TIMEOUT_SECONDS", 10.0),
            model_timeout_seconds=_seconds(values, "MODEL_TIMEOUT_SECONDS", 120.0),
            max_requests=_integer(values, "MAX_REQUESTS", 20),
            max_results_per_query=_integer(values, "MAX_RESULTS_PER_QUERY", 10),
            max_response_bytes=_integer(values, "MAX_RESPONSE_BYTES", 1_000_000),
            storage_path=_text(values, "STORAGE_PATH", ".deep_search_runs"),
            search_api_key=_secret(values, "SEARCH_API_KEY"),
            model_api_key=_secret(values, "MODEL_API_KEY") or _secret(values, "GEMINI_API_KEY"),
        )

    def to_safe_dict(self) -> dict[str, Any]:
        """Return configuration suitable for logs, reports, and debug output."""

        return {
            "app_env": self.app_env,
            "search_provider": self.search_provider,
            "model_provider": self.model_provider,
            "model_name": self.model_name,
            "request_timeout_seconds": self.request_timeout_seconds,
            "model_timeout_seconds": self.model_timeout_seconds,
            "max_requests": self.max_requests,
            "max_results_per_query": self.max_results_per_query,
            "max_response_bytes": self.max_response_bytes,
            "storage_path": self.storage_path,
            "search_api_key_configured": bool(self.search_api_key),
            "model_api_key_configured": bool(self.model_api_key),
        }

    def new_request_budget(
        self, clock: Callable[[], float] = time.monotonic
    ) -> RequestBudget:
        """Create a budget for a bounded provider-backed run."""

        return RequestBudget(
            max_requests=self.max_requests,
            timeout_seconds=self.request_timeout_seconds,
            clock=clock,
        )


def load_config(environ: Mapping[str, str] | None = None) -> AppConfig:
    """Load and validate application configuration."""

    return AppConfig.from_environment(environ)
