"""Dependency-free WSGI API and static web application."""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any, Callable, Iterable
from urllib.parse import unquote

from deep_search_agents.ui.service import RequestValidationError, RunService


StartResponse = Callable[[str, list[tuple[str, str]]], None]


class WebApplication:
    """Serve the UI and a small JSON research-run API."""

    MAX_REQUEST_BYTES = 16_384
    STATIC_FILES = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    }

    def __init__(
        self,
        service: RunService,
        *,
        mode: str = "deterministic-local",
        report_generation: str = "evidence-preview",
    ) -> None:
        self.service = service
        self.mode = mode
        self.report_generation = report_generation

    def __call__(
        self, environ: dict[str, Any], start_response: StartResponse
    ) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = unquote(str(environ.get("PATH_INFO", "/")))
        try:
            if method == "GET" and path in self.STATIC_FILES:
                name, content_type = self.STATIC_FILES[path]
                body = files("deep_search_agents.ui").joinpath("static", name).read_bytes()
                return self._respond(start_response, "200 OK", body, content_type)
            if method == "GET" and path == "/api/health":
                return self._json(
                    start_response,
                    "200 OK",
                    {
                        "mode": self.mode,
                        "ready": True,
                        "report_generation": self.report_generation,
                    },
                )
            if method == "POST" and path == "/api/runs":
                payload = self._read_json(environ)
                snapshot = self.service.submit(payload.get("question"))
                return self._json(start_response, "202 Accepted", snapshot.to_dict())
            if method == "GET" and path.startswith("/api/runs/"):
                run_id = path.removeprefix("/api/runs/")
                if not run_id or "/" in run_id:
                    return self._not_found(start_response)
                snapshot = self.service.get(run_id)
                if snapshot is None:
                    return self._not_found(start_response, "Research run was not found.")
                return self._json(start_response, "200 OK", snapshot.to_dict())
            if path.startswith("/api/"):
                return self._not_found(start_response, "API route was not found.")
            return self._not_found(start_response)
        except RequestValidationError as error:
            return self._json(start_response, "400 Bad Request", {"error": error.as_dict()})
        except ValueError as error:
            return self._json(
                start_response,
                "400 Bad Request",
                {"error": {"code": "invalid_json", "message": str(error)}},
            )

    def _read_json(self, environ: dict[str, Any]) -> dict[str, Any]:
        raw_length = environ.get("CONTENT_LENGTH", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValueError("Content-Length must be an integer.") from error
        if length < 1:
            raise ValueError("Request body must be a JSON object.")
        if length > self.MAX_REQUEST_BYTES:
            raise RequestValidationError("Request body is too large.", field="body")
        body = environ["wsgi.input"].read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Request body must contain valid UTF-8 JSON.") from error
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")
        return payload

    @staticmethod
    def _respond(
        start_response: StartResponse,
        status: str,
        body: bytes,
        content_type: str,
    ) -> tuple[bytes]:
        start_response(
            status,
            [
                ("Content-Type", content_type),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return (body,)

    def _json(
        self, start_response: StartResponse, status: str, payload: dict[str, Any]
    ) -> tuple[bytes]:
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return self._respond(start_response, status, body, "application/json; charset=utf-8")

    def _not_found(
        self, start_response: StartResponse, message: str = "Page was not found."
    ) -> tuple[bytes]:
        return self._json(
            start_response,
            "404 Not Found",
            {"error": {"code": "not_found", "message": message}},
        )


def create_app(
    service: RunService,
    *,
    mode: str = "deterministic-local",
    report_generation: str = "evidence-preview",
) -> WebApplication:
    return WebApplication(
        service,
        mode=mode,
        report_generation=report_generation,
    )


__all__ = ["WebApplication", "create_app"]
