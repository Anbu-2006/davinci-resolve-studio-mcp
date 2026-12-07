"""Shapes in Fusion by file: the points of a mask, of a planar tracker's pattern, or of a paint stroke.

Fusion has no script call that writes the points of a polyline (the Fusion 8 Scripting Guide reads them with GetBezierPolyline and
converts them, nothing more). But a tool writes its settings to a file and loads them back (Tool.SaveSettings, Tool.LoadSettings), and the
points are in that file. Measured on Resolve 21.2.0.6 (0.4.1, Phase 2): points written this way are read back exactly, a PlanarTracker
tracks with such a pattern, and a paint stroke written this way renders.

Points are in Fusion's own shape units: 0,0 is the middle of the picture, x goes from -0.5 (left edge) to 0.5 (right edge), y goes up.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from .errors import ResolveError, need


def polyline_text(points: list[list[float]], closed: bool) -> str:
    rows = ",\n".join(f"{{ Linear = true, X = {float(x):.6f}, Y = {float(y):.6f}, LX = 0, LY = 0, RX = 0, RY = 0 }}" for x, y in points)
    return "Polyline {\n" + ("Closed = true,\n" if closed else "") + "Points = {\n" + rows + "\n}\n}"


def _block_end(text: str, start: int) -> int:
    """Index just after the '}' that closes the '{' at text[start]."""
    depth, quoted = 0, False
    for i in range(start, len(text)):
        ch = text[i]
        if ch == '"' and text[i - 1] != "\\":
            quoted = not quoted
        elif not quoted and ch == "{":
            depth += 1
        elif not quoted and ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise ResolveError("CALL_FAILED", "The settings file of the Fusion tool could not be read (its braces do not close).")


def _key(input_id: str) -> str:
    return input_id if re.fullmatch(r"[A-Za-z_]\w*", input_id) else f'["{input_id}"]'


def replace_input(text: str, tool_name: str, input_id: str, value: str) -> str:
    """The settings text with one input of one tool set to a fixed value (a link to a spline or path is replaced)."""
    head = re.search(rf'(?<![\w."]){re.escape(tool_name)}\s*=\s*[\w.]+\s*\{{', text)  # the tool's own table, not a SourceOp
    need(head, "CALL_FAILED", f"The settings of '{tool_name}' do not name the tool.")
    assert head is not None
    tool_end = _block_end(text, head.end() - 1)
    body = text[head.end() - 1 : tool_end]
    inputs = re.search(r"\bInputs\s*=\s*(?:ordered\(\)\s*)?\{", body)
    new_input = f"{_key(input_id)} = Input {{ Value = {value}, }},"
    if inputs is None:  # nothing set yet: add an Inputs table
        body = body[:1] + f"\nInputs = {{\n{new_input}\n}},\n" + body[1:]
        return text[: head.end() - 1] + body + text[tool_end:]
    open_at = inputs.end() - 1
    close_at = _block_end(body, open_at)
    table = body[open_at:close_at]
    old = re.search(rf"(?m)(^|[\s{{,]){re.escape(_key(input_id))}\s*=\s*Input\s*\{{", table)
    if old is None:
        table = table[:1] + "\n" + new_input + table[1:]
    else:
        start = old.start() + len(old.group(1))
        end = _block_end(table, old.end() - 1)
        if table[end : end + 1] == ",":
            end += 1
        table = table[:start] + new_input + table[end:]
    body = body[:open_at] + table + body[close_at:]
    return text[: head.end() - 1] + body + text[tool_end:]


def points_of(value: Any) -> list[list[float]]:
    """[[x, y], ...] from what GetInput gives for a polyline (with or without the Points table)."""
    if isinstance(value, dict) and isinstance(value.get("Value"), dict):
        value = value["Value"]
    if isinstance(value, dict) and isinstance(value.get("Points"), dict):
        value = value["Points"]
    if not isinstance(value, dict):
        return []
    # Resolve gives the point numbers next to other keys such as Closed (measured on 21.2.0.6): keep only the numbered points
    numbered = [k for k in value if str(k).replace(".", "", 1).isdigit() and isinstance(value[k], dict)]
    rows = [value[k] for k in sorted(numbered, key=lambda k: float(k))]
    return [[round(float(p.get("X", 0.0)), 5), round(float(p.get("Y", 0.0)), 5)] for p in rows if "X" in p and "Y" in p]


def write_polyline(tool: Any, input_id: str, points: list[list[float]], closed: bool, folder: Path) -> dict[str, Any]:
    """Write the points into one input of a tool through its settings file, and read them back."""
    need(len(points) >= 2, "BAD_ARGUMENTS", "A shape needs at least 2 points.")
    need(
        all(len(p) == 2 and all(-2.0 <= float(v) <= 2.0 for v in p) for p in points),
        "BAD_ARGUMENTS",
        "Points are [x, y] in Fusion's shape units (about -0.5 to 0.5).",
    )
    folder.mkdir(parents=True, exist_ok=True)
    name = str((tool.GetAttrs() or {}).get("TOOLS_Name"))
    tag = uuid.uuid4().hex[:8]
    before, after = folder / f"{name}_{tag}_before.setting", folder / f"{name}_{tag}.setting"
    need(tool.SaveSettings(str(before)) and before.is_file(), "CALL_FAILED", f"Fusion did not save the settings of '{name}'.")
    text = replace_input(before.read_text(encoding="utf-8"), name, input_id, polyline_text(points, closed))
    after.write_text(text, encoding="utf-8")
    need(tool.LoadSettings(str(after)), "CALL_FAILED", f"Fusion did not load the new settings of '{name}'.")
    got = points_of(tool.GetInput(input_id))
    want = [[round(float(x), 5), round(float(y), 5)] for x, y in points]
    ok = len(got) == len(want) and all(abs(a - b) < 1e-4 for p, q in zip(got, want, strict=True) for a, b in zip(p, q, strict=True))
    return {"input": input_id, "points": got, "verify": "verified" if ok else "mismatch", "file": str(after)}
