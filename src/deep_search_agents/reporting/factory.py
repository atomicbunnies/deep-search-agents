"""Composition helpers for deterministic and optional Gemini report modes."""

from __future__ import annotations

from typing import Any

from deep_search_agents.config import AppConfig, ConfigurationError
from deep_search_agents.reporting.generator import CitationBackedReportGenerator
from deep_search_agents.reporting.gemini import GeminiReportGenerator


def create_report_generator(config: AppConfig, *, client: Any | None = None):
    """Create the configured report generator without silently changing modes."""

    if config.model_provider == "local":
        return CitationBackedReportGenerator()
    if config.model_provider == "gemini":
        return GeminiReportGenerator(
            model_name=config.model_name,
            api_key=config.model_api_key,
            client=client,
            timeout_seconds=config.request_timeout_seconds,
        )
    raise ConfigurationError(
        f"unsupported MODEL_PROVIDER: {config.model_provider}",
        field_name="MODEL_PROVIDER",
    )


__all__ = ["create_report_generator"]
