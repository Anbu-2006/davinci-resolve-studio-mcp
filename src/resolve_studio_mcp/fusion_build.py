"""Our own Fusion title templates, written as .setting text (Fusion's plain-text format for macros).

Each template is one macro with one picture output, no picture input, and a few controls in the Inspector. Nothing here comes
from Blackmagic's templates. `python -m resolve_studio_mcp.fusion_build FOLDER` writes the files.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

PREFIX = "RSMCP "


def value(v: Any) -> str:
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(value(x) for x in v) + " }"
    return repr(v)


class Macro:
    def __init__(self, name: str) -> None:
        self.name, self.id = name, "RSMCP_" + "".join(ch for ch in name if ch.isalnum())
        self.tools: list[str] = []
        self.controls: list[str] = []
        self.published: dict[tuple[str, str], str] = {}  # (tool, input) -> the macro's own input
        self.out = ""

    def tool(self, name: str, kind: str, inputs: dict[str, Any], links: dict[str, tuple[str, str]] | None = None, pos: int = 0) -> str:
        rows = [f"\t\t\t\t\t\t{k if k.isidentifier() else '[' + value(k) + ']'} = Input {{ Value = {value(v)}, }}," for k, v in inputs.items()]
        rows += [f'\t\t\t\t\t\t{k} = Input {{ SourceOp = "{src}", Source = "{port}", }},' for k, (src, port) in (links or {}).items()]
        self.tools.append(
            f"\t\t\t\t{name} = {kind} {{\n\t\t\t\t\tCtrlWShown = false,\n\t\t\t\t\tInputs = {{\n"
            + "\n".join(rows)
            + f"\n\t\t\t\t\t}},\n\t\t\t\t\tViewInfo = OperatorInfo {{ Pos = {{ {110 * len(self.tools)}, {pos * 33} }} }},\n\t\t\t\t}},"
        )
        self.out = name
        return name

    def spline(self, name: str, keys: dict[float, float]) -> str:
        rows = ", ".join(f"[{f}] = {{ {v} }}" for f, v in sorted(keys.items()))
        self.tools.append(f"\t\t\t\t{name} = BezierSpline {{\n\t\t\t\t\tKeyFrames = {{ {rows} }},\n\t\t\t\t}},")
        return name

    def control(self, tool: str, source: str, label: str, default: Any = None) -> None:
        extra = f", Default = {value(default)}" if default is not None else ""
        n = len(self.controls) + 1
        self.published[(tool, source)] = f"Input{n}"
        self.controls.append(f'\t\t\t\tInput{n} = InstanceInput {{ SourceOp = "{tool}", Source = "{source}", Name = "{label}"{extra}, }},')

    def text(self) -> str:
        return (
            "{\n\tTools = ordered() {\n"
            + f"\t\t{self.id} = MacroOperator {{\n\t\t\tInputs = ordered() {{\n"
            + "\n".join(self.controls)
            + "\n\t\t\t},\n\t\t\tOutputs = {\n"
            + f'\t\t\t\tMainOutput1 = InstanceOutput {{ SourceOp = "{self.out}", Source = "Output", }},\n'
            + "\t\t\t},\n\t\t\tViewInfo = GroupInfo { Pos = { 0, 0 } },\n\t\t\tTools = ordered() {\n"
            + "\n".join(self.tools)
            + "\n\t\t\t},\n\t\t},\n\t},\n"
            + f'\tActiveTool = "{self.id}"\n}}\n'
        )


FULL = {"UseFrameFormatSettings": 1}


def back(m: Macro, name: str, color: tuple[float, float, float, float], mask: str = "") -> str:
    r, g, b, a = color
    return m.tool(
        name,
        "Background",
        {**FULL, "TopLeftRed": r, "TopLeftGreen": g, "TopLeftBlue": b, "TopLeftAlpha": a},
        {"EffectMask": (mask, "Mask")} if mask else None,
    )


def words(
    m: Macro,
    name: str,
    text: str,
    size: float,
    center: tuple[float, float],
    color: tuple[float, float, float] = (1, 1, 1),
    align: int = 0,
    style: str = "Bold",
) -> str:
    return m.tool(
        name,
        "TextPlus",
        {
            **FULL,
            "StyledText": text,
            "Font": "Open Sans",
            "Style": style,
            "Size": size,
            "Center": list(center),
            "Red1": color[0],
            "Green1": color[1],
            "Blue1": color[2],
            "HorizontalLeftCenterRight": align,
        },
    )


def merge(m: Macro, name: str, below: str, above: str) -> str:
    return m.tool(name, "Merge", {}, {"Background": (below, "Output"), "Foreground": (above, "Output")})


def lower_third() -> Macro:
    m = Macro("Lower Third")
    m.tool("Bar", "RectangleMask", {"Center": [0.22, 0.13], "Width": 0.36, "Height": 0.11, "CornerRadius": 0.1, "SoftEdge": 0.0})
    back(m, "Panel", (0.06, 0.07, 0.1, 0.85), "Bar")
    words(m, "NameText", "Name", 0.04, (0.06, 0.15), align=-1)
    words(m, "RoleText", "Role", 0.024, (0.06, 0.1), (0.8, 0.84, 0.9), align=-1, style="Regular")
    merge(m, "Join1", "Panel", "NameText")
    merge(m, "Join2", "Join1", "RoleText")
    for tool, source, label, default in (
        ("NameText", "StyledText", "Name", None),
        ("RoleText", "StyledText", "Role", None),
        ("NameText", "Font", "Font", None),
        ("NameText", "Size", "Name size", 0.04),
        ("RoleText", "Size", "Role size", 0.024),
        ("Panel", "TopLeftRed", "Panel red", 0.06),
        ("Panel", "TopLeftGreen", "Panel green", 0.07),
        ("Panel", "TopLeftBlue", "Panel blue", 0.1),
        ("Panel", "TopLeftAlpha", "Panel strength", 0.85),
        ("Bar", "Center", "Panel position", None),
        ("Bar", "Width", "Panel width", 0.36),
    ):
        m.control(tool, source, label, default)
    return m


def word_caption() -> Macro:
    m = Macro("Word Caption")
    m.spline("Pop", {0: 0.07, 3: 0.1, 5: 0.09})
    m.tools.append(
        "\t\t\t\tWord = TextPlus {\n\t\t\t\t\tCtrlWShown = false,\n\t\t\t\t\tInputs = {\n"
        + "\n".join(
            f"\t\t\t\t\t\t{k} = Input {{ Value = {value(v)}, }},"
            for k, v in {
                **FULL,
                "StyledText": "WORD",
                "Font": "Open Sans",
                "Style": "ExtraBold",
                "Center": [0.5, 0.36],
                "Red1": 1,
                "Green1": 1,
                "Blue1": 1,
                "Enabled2": 1,
                "Red2": 0,
                "Green2": 0,
                "Blue2": 0,
                "Thickness2": 0.12,
            }.items()
        )
        + '\n\t\t\t\t\t\tSize = Input { SourceOp = "Pop", Source = "Value", },\n\t\t\t\t\t},\n\t\t\t\t\tViewInfo = OperatorInfo { Pos = { 0, 0 } },\n\t\t\t\t},'
    )
    m.out = "Word"
    for source, label in (
        ("StyledText", "Word"),
        ("Font", "Font"),
        ("Style", "Style"),
        ("Center", "Position"),
        ("Red1", "Red"),
        ("Green1", "Green"),
        ("Blue1", "Blue"),
        ("Thickness2", "Outline"),
    ):
        m.control("Word", source, label)
    return m


def title_card() -> Macro:
    m = Macro("Title Card")
    back(m, "Ground", (0.04, 0.05, 0.08, 1))
    words(m, "TitleText", "Title", 0.09, (0.5, 0.55))
    words(m, "SubText", "Subtitle", 0.035, (0.5, 0.43), (0.75, 0.8, 0.9), style="Regular")
    merge(m, "Join1", "Ground", "TitleText")
    merge(m, "Join2", "Join1", "SubText")
    for tool, source, label, default in (
        ("TitleText", "StyledText", "Title", None),
        ("SubText", "StyledText", "Subtitle", None),
        ("TitleText", "Font", "Font", None),
        ("TitleText", "Size", "Title size", 0.09),
        ("Ground", "TopLeftRed", "Background red", 0.04),
        ("Ground", "TopLeftGreen", "Background green", 0.05),
        ("Ground", "TopLeftBlue", "Background blue", 0.08),
        ("Ground", "TopLeftAlpha", "Background strength", 1),
    ):
        m.control(tool, source, label, default)
    return m


def callout_box() -> Macro:
    m = Macro("Callout Box")
    m.tool("Frame", "RectangleMask", {"Center": [0.5, 0.5], "Width": 0.3, "Height": 0.2, "Solid": 0, "BorderWidth": 0.004, "CornerRadius": 0.05})
    back(m, "Line", (1, 0.75, 0.1, 1), "Frame")
    words(m, "LabelText", "Look here", 0.035, (0.5, 0.64), (1, 0.75, 0.1))
    merge(m, "Join1", "Line", "LabelText")
    for tool, source, label, default in (
        ("LabelText", "StyledText", "Text", None),
        ("LabelText", "Center", "Text position", None),
        ("LabelText", "Size", "Text size", 0.035),
        ("Frame", "Center", "Box position", None),
        ("Frame", "Width", "Box width", 0.3),
        ("Frame", "Height", "Box height", 0.2),
        ("Frame", "BorderWidth", "Line width", 0.004),
        ("Line", "TopLeftRed", "Red", 1),
        ("Line", "TopLeftGreen", "Green", 0.75),
        ("Line", "TopLeftBlue", "Blue", 0.1),
    ):
        m.control(tool, source, label, default)
    return m


def progress_bar() -> Macro:
    m = Macro("Progress Bar")
    m.tool("Track", "RectangleMask", {"Center": [0.5, 0.008], "Width": 1.0, "Height": 0.016})
    back(m, "Rest", (1, 1, 1, 0.2), "Track")
    m.tool("Done", "RectangleMask", {"Center": [0.25, 0.008], "Width": 0.5, "Height": 0.016})
    back(m, "Fill", (1, 0.25, 0.2, 1), "Done")
    merge(m, "Join1", "Rest", "Fill")
    for tool, source, label, default in (
        ("Done", "Width", "Done (0 to 1)", 0.5),
        ("Done", "Center", "Done position", None),
        ("Fill", "TopLeftRed", "Red", 1),
        ("Fill", "TopLeftGreen", "Green", 0.25),
        ("Fill", "TopLeftBlue", "Blue", 0.2),
        ("Rest", "TopLeftAlpha", "Rest strength", 0.2),
    ):
        m.control(tool, source, label, default)
    return m


def end_card() -> Macro:
    m = Macro("End Card")
    back(m, "Ground", (0.05, 0.05, 0.07, 1))
    words(m, "ThanksText", "Thanks for watching", 0.07, (0.5, 0.62))
    m.tool("Button", "RectangleMask", {"Center": [0.5, 0.4], "Width": 0.26, "Height": 0.12, "CornerRadius": 0.5})
    back(m, "ButtonFill", (0.9, 0.15, 0.15, 1), "Button")
    words(m, "ButtonText", "Subscribe", 0.04, (0.5, 0.4))
    merge(m, "Join1", "Ground", "ThanksText")
    merge(m, "Join2", "Join1", "ButtonFill")
    merge(m, "Join3", "Join2", "ButtonText")
    for tool, source, label, default in (
        ("ThanksText", "StyledText", "Text", None),
        ("ButtonText", "StyledText", "Button text", None),
        ("ThanksText", "Font", "Font", None),
        ("ButtonFill", "TopLeftRed", "Button red", 0.9),
        ("ButtonFill", "TopLeftGreen", "Button green", 0.15),
        ("ButtonFill", "TopLeftBlue", "Button blue", 0.15),
        ("Ground", "TopLeftAlpha", "Background strength", 1),
    ):
        m.control(tool, source, label, default)
    return m


TEMPLATES = {
    "lower_third": lower_third,
    "word_caption": word_caption,
    "title_card": title_card,
    "callout_box": callout_box,
    "progress_bar": progress_bar,
    "end_card": end_card,
}


def title_name(key: str) -> str:
    """The name Resolve shows in its Effects Library."""
    return PREFIX + TEMPLATES[key]().name


def check(text: str) -> None:
    """Braces and quotes must match; Fusion drops a broken file without a word."""
    depth, inside, skip = 0, False, False
    for ch in text:
        if skip:
            skip = False
        elif inside:
            if ch == "\\":
                skip = True
            elif ch == '"':
                inside = False
        elif ch == '"':
            inside = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("a closing brace too many")
    if depth or inside:
        raise ValueError("a brace or quote is not closed")


def write(folder: Path, keys: list[str] | None = None) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for key in keys or list(TEMPLATES):
        text = TEMPLATES[key]().text()
        check(text)
        path = folder / f"{title_name(key)}.setting"
        path.write_text(text, encoding="utf-8", newline="\n")
        out.append(path)
    return out


if __name__ == "__main__":
    for p in write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")):
        print(p)
