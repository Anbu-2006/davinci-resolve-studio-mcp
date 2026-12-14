"""Typed outputs (JSON schema) of the main tools."""

from __future__ import annotations

from typing import Any

TEXT, NUM, INT, BOOL = {"type": "string"}, {"type": "number"}, {"type": "integer"}, {"type": "boolean"}
OBJ: dict[str, Any] = {"type": "object"}


def many(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def obj(required: tuple[str, ...] = (), **props: Any) -> dict[str, Any]:
    return {"type": "object", "properties": props, **({"required": list(required)} if required else {})}


# One `type` per branch: a client that maps schemas onto a single-type dialect (Gemini's OpenAPI subset) keeps them (Inspector --strict).
NULLABLE_TEXT = {"anyOf": [{"type": "string"}, {"type": "null"}]}
NULLABLE_OBJ = {"anyOf": [{"type": "object"}, {"type": "null"}]}


def envelope(**result: Any) -> dict[str, Any]:
    """Every answer has this outside; result holds what the tool found or did."""
    return obj(
        ("ok", "status", "execution_id"),
        ok=BOOL,
        status={"type": "string", "enum": ["success", "partial", "blocked", "failed"]},
        execution_id=TEXT,
        verification={
            "anyOf": [{"type": "string", "enum": ["verified", "silent_failure", "mismatch", "contradiction", "unverifiable"]}, {"type": "null"}]
        },
        dry_run=BOOL,
        confirm_token=TEXT,
        plan_checksum=TEXT,
        destructive=BOOL,
        changes=many(TEXT),
        warnings=many(TEXT),
        known_limitations=OBJ,
        backup_made=TEXT,
        snapshot=TEXT,
        result=obj(**result),
        error=obj(code=TEXT, message=TEXT, fix=TEXT, retryable=BOOL),
    )


HANDLE = obj(handle=TEXT, name=TEXT)
OUTPUTS: dict[str, dict[str, Any]] = {
    "status": envelope(
        server=TEXT,
        python=TEXT,
        connected=BOOL,
        resolve=obj(product=TEXT, version=TEXT, page=NULLABLE_TEXT, project=NULLABLE_TEXT, project_may_be_changed=BOOL),
        settings=OBJ,
        folders=OBJ,
        problem=OBJ,
        api_methods_known=INT,
    ),
    "state_snapshot": envelope(
        version=TEXT,
        page=NULLABLE_TEXT,
        project=OBJ,
        timelines=many(HANDLE),
        open_timeline=NULLABLE_OBJ,
        media_pool=obj(bins=INT, clips=INT),
        render=OBJ,
    ),
    "find": envelope(items=many(OBJ), total=INT, next_cursor=INT),
    "call": envelope(call=TEXT, result={}, plan=OBJ),
    "batch": envelope(results=many(OBJ), done=INT, asked_for=INT, failed_calls=many(INT), plan=OBJ),
    "timeline_versions": envelope(
        timeline=HANDLE, snapshots=many(obj(snapshot=TEXT, reason=TEXT, items=INT, can_restore=BOOL)), changes=many(TEXT), plan=OBJ
    ),
    "edit_plan": envelope(
        valid=BOOL,
        problems=many(OBJ),
        operations=many(OBJ),
        timeline=HANDLE,
        differences=many(OBJ),
        counts=OBJ,
        confirm_token=TEXT,
        plan_checksum=TEXT,
    ),
    # not "review": it answers with pictures, and an output schema obliges structured content next to them (MCP), which some apps hide
}
