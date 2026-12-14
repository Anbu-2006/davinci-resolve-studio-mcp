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
    "CONFIRMATION_REQUIRED": "Show the plan to the user and, if they agree, repeat the same call with dry_run=false and confirm_token.",
    "TOKEN_INVALID": "Run the call again with dry_run=true to get a new confirm_token.",
    "PLAN_MISMATCH": "Run the call again with dry_run=true, because the request or the timeline changed since the plan was made.",
    "SESSION_ENDED": "Start a new work session with begin_work_session, or make the change with a dry run.",
    "TIMELINE_REQUIRED": "Pass timeline with a handle (tl:...) from list_timelines.",
    "WRONG_TIMELINE": "Pass the handle of the timeline that holds these clips.",
    "TRAP": "Read the known limitation, and pass acknowledge_trap=true only if the user accepts it.",
    "DEPENDENCY_MISSING": "Install the missing program with the command given here, then try again.",
    "LICENSE_BLOCKED": "Choose other material, or record a licence that allows this use.",
    "RATE_LIMITED": "Wait the number of seconds given here, or use the files you already have.",
    "PROJECT_NOT_ALLOWED": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, or open an allowed project.",
    "NOT_APPROVED": "Change it as the user wants, and ask again.",
    "GATE_FAILED": "Fix what the gate report lists, then try again.",
    "WAITING_APPROVAL": "Tell the person how to approve (the PC window or the code on their phone), then repeat exactly the same call.",
    "READONLY": "Remove RESOLVE_STUDIO_MCP_READONLY=1 and restart the server to allow changes.",
    "FEATURE_DISABLED": "Turn the feature on with its environment variable and restart the server.",
    "PATH_NOT_ALLOWED": "Use the server's output folder, or add the folder to RESOLVE_STUDIO_MCP_ALLOWED_DIRS.",
    "BACKUP_FAILED": "Save the project in Resolve under a proper name, check the disk has space, and try again.",
    "CALL_FAILED": "Check the arguments and the state of Resolve, then try again.",
    "KNOWN_CRASH": "Do this step by hand in Resolve, because this call is known to crash it.",
    "UI_NOT_FOREGROUND": "Bring the Resolve window to the front and try again.",
    "WINDOW_MINIMISED": "Ask the person to restore Resolve's window (it may stay behind other windows), then look again.",
    "INDEX_MISSING": "Install DaVinci Resolve Studio 21.1 or newer and run resolve-studio-mcp-setup.",
    "INTERNAL": "Report this with the log file named by the status tool.",
    # pro upgrade M1 watchdogs
    "NAME_TAKEN": "Use the free name given here, or another name that no timeline in the project has.",
    "FILE_EXISTS": "Pass overwrite=true if the old file may be replaced, or choose another path.",
    "WOULD_OVERLAP": "Trim so the clip stays clear of its neighbours on the same track, or move the neighbour first.",
    "FONT_MISSING": "Use a font that is installed in Windows (the answer names close matches), or install the font first.",
}


RETRYABLE = {
    "RATE_LIMITED",
    "RESOLVE_NOT_RUNNING",
    "SCRIPTING_UNAVAILABLE",
    "RESOLVE_BUSY",
    "TIMEOUT",
    "UI_NOT_FOREGROUND",
    "WINDOW_MINIMISED",
    "PLAN_MISMATCH",
    "TOKEN_INVALID",
}
# the request was stopped by a rule, not by a fault
BLOCKED = {
    "SESSION_ENDED",
    "CONFIRMATION_REQUIRED",
    "NOT_APPROVED",
    "TOKEN_INVALID",
    "PLAN_MISMATCH",
    "PROJECT_NOT_ALLOWED",
    "READONLY",
    "FEATURE_DISABLED",
    "PATH_NOT_ALLOWED",
    "KNOWN_CRASH",
    "NAME_TAKEN",
    "FILE_EXISTS",
    "WOULD_OVERLAP",
    "TRAP",
    "LICENSE_BLOCKED",
    "TIMELINE_REQUIRED",
    "WRONG_TIMELINE",
    "BACKUP_FAILED",
}


# H.7: errors that teach. The one next call for a code (a more precise one in the error itself wins), and the page to read.
NEXT: dict[str, tuple[str, dict[str, Any]]] = {
    "RESOLVE_NOT_RUNNING": ("status", {}),
    "NO_PROJECT": ("project_manager", {"action": "list"}),
    "NO_TIMELINE": ("state_snapshot", {}),
    "TIMELINE_REQUIRED": ("state_snapshot", {}),
    "HANDLE_STALE": ("state_snapshot", {}),
    "AMBIGUOUS": ("state_snapshot", {}),
    "UNKNOWN_TOOL": ("activate_toolset", {}),
    "WAITING_APPROVAL": ("approvals", {"action": "list"}),
    "TIMEOUT": ("jobs", {"action": "recent"}),
    "RESOLVE_BUSY": ("workbench_status", {}),
    "READONLY": ("workbench_status", {}),
    "DEPENDENCY_MISSING": ("packages", {"action": "list"}),
    "WINDOW_MINIMISED": ("resolve_app", {"action": "restore"}),
    "TOKEN_INVALID": ("capabilities", {}),
    "NOT_SUPPORTED_IN_THIS_VERSION": ("capabilities", {}),
    "FEATURE_DISABLED": ("handover", {"action": "checklist"}),
}
LEARN: dict[str, str] = {
    "WAITING_APPROVAL": "approvals",
    "NOT_APPROVED": "approvals",
    "CONFIRMATION_REQUIRED": "chat-limits",
    "TOKEN_INVALID": "chat-limits",
    "PLAN_MISMATCH": "chat-limits",
    "TIMEOUT": "chat-limits",
    "GATE_FAILED": "approach",
}


class ResolveError(Exception):
    def __init__(self, code: str, message: str, fix: str = "", **extra: Any) -> None:
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, code in RETRYABLE
        self.fix = fix or FIXES.get(code, FIXES["CALL_FAILED"])
        self.extra = extra

    def to_dict(self) -> dict[str, Any]:
        """The old fields (code, message, fix, retryable) and the teaching ones (H.7): what, next {tool, args}, learn, did_you_mean."""
        out: dict[str, Any] = {"code": self.code, "message": self.message[:900], "fix": self.fix[:600], "retryable": self.retryable}
        out["what"] = out["message"]
        nxt = NEXT.get(self.code)
        if nxt:
            out["next"] = {"tool": nxt[0], "args": dict(nxt[1])}
        out["learn"] = LEARN.get(self.code, "troubleshooting")
        return {**out, **self.extra}


class NeedsConfirmation(ResolveError):
    """Raised instead of doing a destructive action; carries a preview of what would change."""

    def __init__(self, preview: dict[str, Any]) -> None:
        super().__init__("CONFIRMATION_REQUIRED", "Nothing was deleted or overwritten yet: this needs the user's agreement.", preview=preview)


def need(cond: Any, code: str, message: str, fix: str = "") -> Any:
    """Return cond if truthy, otherwise raise ResolveError."""
    if not cond:
        raise ResolveError(code, message, fix)
    return cond
