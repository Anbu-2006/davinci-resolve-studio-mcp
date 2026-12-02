"""Structured errors. Every failure reaches the client as {code, message, fix}; fix is one sentence."""

from __future__ import annotations

from typing import Any

# code -> default one-sentence fix (also the error table in README.md; tests keep them in step)
FIXES: dict[str, str] = {
    "RESOLVE_NOT_RUNNING": "Resolve is closed: start DaVinci Resolve Studio and open a project.",
    "SCRIPTING_UNAVAILABLE": "In Resolve set Preferences > System > General > External scripting using = Local, then restart Resolve.",
    "NOT_STUDIO": "Use DaVinci Resolve Studio, because the free edition cannot be controlled from outside since 21.1.",
    "LIBRARY_NOT_FOUND": "Install DaVinci Resolve Studio, or set RESOLVE_SCRIPT_LIB to the full path of fusionscript.dll.",
    "PYTHON_ABI": "Run the server with 64-bit Python 3.10, 3.11 or 3.12.",
    "RESOLVE_BUSY": "Wait for the running call to finish, or close any dialog that is open in Resolve.",
    "TIMEOUT": "Look for an open dialog in Resolve, close it, and try again.",
    "NOT_SUPPORTED_IN_THIS_VERSION": "Update DaVinci Resolve Studio, or use a different tool for this step.",
    "NO_PROJECT": "Open a project in Resolve first.",
    "NO_TIMELINE": "Create or open a timeline first.",
    "NOT_FOUND": "List the objects again and use a handle or an exact name from that list.",
    "AMBIGUOUS": "Use the handle instead of the name, because several objects share that name.",
    "HANDLE_STALE": "The object was deleted or belongs to another project: list the objects again.",
    "BAD_ARGUMENTS": "Correct the arguments and call the tool again.",
    "UNKNOWN_TOOL": "Use a tool from the tool list, or enable its toolset with RESOLVE_STUDIO_MCP_TOOLSETS.",
    "CONFIRMATION_REQUIRED": "Show the preview to the user and call again with confirm=true if they agree.",
    "PROJECT_NOT_ALLOWED": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, or open an allowed project.",
    "READONLY": "Remove RESOLVE_STUDIO_MCP_READONLY=1 and restart the server to allow changes.",
    "FEATURE_DISABLED": "Turn the feature on with its environment variable and restart the server.",
    "PATH_NOT_ALLOWED": "Use the server's output folder, or add the folder to RESOLVE_STUDIO_MCP_ALLOWED_DIRS.",
    "BACKUP_FAILED": "Save the project in Resolve under a proper name, check the disk has space, and try again.",
    "CALL_FAILED": "Check the arguments and the state of Resolve, then try again.",
    "KNOWN_CRASH": "Do this step by hand in Resolve, because this call is known to crash it.",
    "UI_NOT_FOREGROUND": "Bring the Resolve window to the front and try again.",
    "INDEX_MISSING": "Install DaVinci Resolve Studio 21.1 or newer and run resolve-studio-mcp-setup.",
    "INTERNAL": "Report this with the log file named by the status tool.",
}


class ResolveError(Exception):
    def __init__(self, code: str, message: str, fix: str = "", **extra: Any) -> None:
        super().__init__(message)
        self.code, self.message = code, message
        self.fix = fix or FIXES.get(code, FIXES["CALL_FAILED"])
        self.extra = extra

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "fix": self.fix, **self.extra}


class NeedsConfirmation(ResolveError):
    """Raised instead of doing a destructive action; carries a preview of what would change."""

    def __init__(self, preview: dict[str, Any]) -> None:
        super().__init__("CONFIRMATION_REQUIRED", "Nothing was changed yet: this action needs confirm=true.", preview=preview)


def need(cond: Any, code: str, message: str, fix: str = "") -> Any:
    """Return cond if truthy, otherwise raise ResolveError."""
    if not cond:
        raise ResolveError(code, message, fix)
    return cond
