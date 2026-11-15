"""Structured errors. Every failure the server reports has a stable code, a message and a one-line fix."""

from __future__ import annotations

from typing import Any


class ResolveStudioError(Exception):
    """An error that is reported to the MCP client as a structured result, not a traceback."""

    def __init__(self, code: str, message: str, fix: str = "", retryable: bool = False, **extra: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix
        self.retryable = retryable
        self.extra = extra

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.fix:
            out["fix"] = self.fix
        out.update(self.extra)
        return out


# Stable error codes (documented in README "Troubleshooting")
RESOLVE_NOT_RUNNING = "RESOLVE_NOT_RUNNING"
SCRIPTING_UNAVAILABLE = "SCRIPTING_UNAVAILABLE"
NOT_STUDIO = "NOT_STUDIO"
LIBRARY_NOT_FOUND = "LIBRARY_NOT_FOUND"
PYTHON_ABI = "PYTHON_ABI"
RESOLVE_BUSY = "RESOLVE_BUSY"
TIMEOUT = "TIMEOUT"
HANDLE_UNKNOWN = "HANDLE_UNKNOWN"
HANDLE_STALE = "HANDLE_STALE"
METHOD_UNKNOWN = "METHOD_UNKNOWN"
UNDOCUMENTED_BLOCKED = "UNDOCUMENTED_BLOCKED"
BAD_ARGUMENTS = "BAD_ARGUMENTS"
CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
TOKEN_INVALID = "TOKEN_INVALID"
PROJECT_NOT_ALLOWED = "PROJECT_NOT_ALLOWED"
PATH_NOT_ALLOWED = "PATH_NOT_ALLOWED"
FEATURE_DISABLED = "FEATURE_DISABLED"
UI_NOT_FOREGROUND = "UI_NOT_FOREGROUND"
CALL_FAILED = "CALL_FAILED"
NOT_FOUND = "NOT_FOUND"
VERIFY_FAILED = "VERIFY_FAILED"
INDEX_MISSING = "INDEX_MISSING"
