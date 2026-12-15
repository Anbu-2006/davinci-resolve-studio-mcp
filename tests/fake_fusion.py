"""A fake Fusion composition: tools, inputs, curves with handles, modifiers, undo groups, and a very simple picture of it.

It behaves as measured on Resolve 21.2.0.6: AddModifier leaves a key at the current frame; SetKeyFrames replaces all keys and gives no answer;
AddTool does not connect when no tool is active; one Comp_Undo takes back a whole undo group; unknown inputs are ignored without an error.
"""

from __future__ import annotations

import copy
from typing import Any

from PIL import Image, ImageDraw

SPLINES = ("BezierSpline", "CubicSpline", "NaturalCubicSpline")
DEFAULTS: dict[str, dict[str, Any]] = {
    "TextPlus": {
        "StyledText": "",
        "Size": 0.08,
        "Center": {1: 0.5, 2: 0.5, 3: 0.0},
        "Red1": 1.0,
        "Green1": 1.0,
        "Blue1": 1.0,
        "Opacity1": 1.0,
        "Font": "Open Sans",
        "Style": "Bold",
        "End": 1.0,
        "Start": 0.0,
    },
    "Transform": {"Center": {1: 0.5, 2: 0.5, 3: 0.0}, "Size": 1.0, "Angle": 0.0, "Pivot": {1: 0.5, 2: 0.5, 3: 0.0}, "Blend": 1.0},
    "Merge": {"Center": {1: 0.5, 2: 0.5, 3: 0.0}, "Size": 1.0, "Angle": 0.0, "Blend": 1.0, "ApplyMode": "Normal"},
    "Background": {"TopLeftRed": 0.0, "TopLeftGreen": 0.0, "TopLeftBlue": 0.0, "TopLeftAlpha": 1.0},
    "RectangleMask": {"Center": {1: 0.5, 2: 0.5, 3: 0.0}, "Width": 0.5, "Height": 0.5},
    "XYPath": {"X": 0.0, "Y": 0.0},
    "StyledTextFollower": {"Order": 7.0, "Delay": 0.0, "DelayType": 1.0, "Text": "", "Opacity1": 1.0, "CharacterOffset": {1: 0.0, 2: 0.0, 3: 0.0}},
}
POINTS = ("Center", "Pivot", "CharacterOffset", "Translate")
PLANAR_BUTTONS = ("SetReferenceTimeToNow", "TrackToEnd", "TrackToStart", "TrackBidirectional")
MISSPELLED = ("Misspelled", "Siez", "Nope")


def bezier(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float], x: float) -> float:
    """Value of the curve at x (x grows along the curve)."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        t = (lo + hi) / 2
        if (1 - t) ** 3 * a[0] + 3 * (1 - t) ** 2 * t * b[0] + 3 * (1 - t) * t * t * c[0] + t**3 * d[0] < x:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    return (1 - t) ** 3 * a[1] + 3 * (1 - t) ** 2 * t * b[1] + 3 * (1 - t) * t * t * c[1] + t**3 * d[1]


class Out:
    def __init__(self, tool: FTool) -> None:
        self.tool = tool

    def GetTool(self) -> FTool:
        return self.tool


class FInput:
    def __init__(self, tool: FTool, name: str) -> None:
        self.tool, self.name, self.ID = tool, name, name

    def GetConnectedOutput(self) -> Any:
        src = self.tool.links.get(self.name)
        return Out(src) if src is not None else None

    def GetAttrs(self) -> dict[str, Any]:
        kind = (
            "Point"
            if self.name in POINTS
            else "Text"
            if self.name in ("StyledText", "Font", "Style", "Text")
            else "Image"
            if self.name in ("Input", "Background", "Foreground", "EffectMask")
            else "Number"
        )
        return {"INPS_ID": self.name, "INPS_Name": self.name, "INPS_DataType": kind}

    def SetExpression(self, text: str | None) -> None:
        self.tool.expressions[self.name] = text

    def GetExpression(self) -> str | None:
        return self.tool.expressions.get(self.name)

    def ConnectTo(self, src: Any) -> None:
        self.tool.ConnectInput(self.name, src)


class FTool:
    def __init__(self, comp: Comp, reg: str) -> None:
        self.comp, self.vals, self.links = comp, copy.deepcopy(DEFAULTS.get(reg, {})), {}
        self.expressions: dict[str, str | None] = {}
        self.keys: dict[float, dict[Any, Any]] = {}  # of a spline
        n = sum(t.attrs["TOOLS_RegID"] == reg for t in comp.tools) + 1
        base = reg.split(".")[-1]  # Dimension.PlanarTracker is named PlanarTracker1, as in Resolve
        self.attrs: dict[str, Any] = {"TOOLS_Name": f"{base}{n}", "TOOLS_RegID": reg, "TOOLB_PassThrough": False}
        self.pos: tuple[float, float] = (0, 0)

    @property
    def Name(self) -> str:
        return str(self.attrs["TOOLS_Name"])

    @property
    def ID(self) -> str:
        return str(self.attrs["TOOLS_RegID"])

    def __getitem__(self, name: str) -> FInput | None:
        return None if name in MISSPELLED else FInput(self, name)

    def __setitem__(self, name: str, value: Any) -> None:
        self.SetInput(name, value)

    def GetAttrs(self) -> dict[str, Any]:
        return dict(self.attrs)

    def SetAttrs(self, a: dict[str, Any]) -> None:
        self.attrs.update({k: v for k, v in a.items() if k in ("TOOLS_Name", "TOOLB_PassThrough", "TOOLB_NameSet")})

    def point(self, v: Any) -> Any:
        return {1: float(v[0]), 2: float(v[1]), 3: 0.0} if isinstance(v, (list, tuple)) and len(v) == 2 else v

    def SetInput(self, i: str, v: Any, t: float | None = None) -> None:
        if i in MISSPELLED:  # Fusion ignores unknown ids without an error
            return
        if self.ID == "Dimension.PlanarTracker" and i in PLANAR_BUTTONS:
            self.press(i)
            return
        link = self.links.get(i)
        if link is not None and link.ID in SPLINES:
            link.keys[float(t if t is not None else self.comp.CurrentTime)] = {1: v}
        elif link is not None and link.ID == "XYPath":
            for axis, value in zip("XY", (v[0], v[1])):
                link.SetInput(axis, value, t)
        elif link is not None and link.ID == "StyledTextFollower":
            link.vals["Text"] = v
        elif link is not None and link.ID == "PolyPath":
            link.vals[t] = v
        else:
            self.vals[i] = self.point(v)

    def GetInput(self, i: str, t: float | None = None) -> Any:
        link = self.links.get(i)
        at = float(t if t is not None else self.comp.CurrentTime)
        if link is None:
            return self.vals.get(i)
        if link.ID in SPLINES:
            return link.value(at)
        if link.ID == "XYPath":
            return {1: link.GetInput("X", at), 2: link.GetInput("Y", at), 3: 0.0}
        if link.ID == "StyledTextFollower":
            return link.vals["Text"]
        if link.ID == "PolyPath":
            return link.vals.get(t)
        return self.vals.get(i)

    def GetInputList(self) -> dict[int, FInput]:
        names = list(dict.fromkeys([*self.vals, *self.links, "Size", "StyledText"]))
        return {n: FInput(self, x) for n, x in enumerate(names, 1)}

    def GetControlPageNames(self) -> dict[int, str]:
        return {1: "Controls", 2: "Common"}

    def AddModifier(self, i: str, m: str) -> bool:
        if i in MISSPELLED:
            return False
        made = FTool(self.comp, m)
        made.attrs["TOOLS_Name"] = f"{self.Name}{i}" if m in SPLINES else made.attrs["TOOLS_Name"]
        before = self.GetInput(i)
        self.links[i] = made
        self.comp.tools.append(made)
        if m in SPLINES:
            made.keys = {float(self.comp.CurrentTime): {1: before if isinstance(before, (int, float)) else 0.0}}
        if m == "StyledTextFollower":
            made.vals["Text"] = before
        return True

    # --- splines
    def value(self, t: float) -> float:
        ks = sorted(self.keys)
        if not ks:
            return 0.0
        if t <= ks[0]:
            return float(self.keys[ks[0]][1])
        if t >= ks[-1]:
            return float(self.keys[ks[-1]][1])
        a = max(k for k in ks if k <= t)
        b = min(k for k in ks if k > t)
        ka, kb = self.keys[a], self.keys[b]
        va, vb = float(ka[1]), float(kb[1])
        ha = ka.get("RH") or {1: (b - a) / 3, 2: (vb - va) / 3}
        hb = kb.get("LH") or {1: -(b - a) / 3, 2: -(vb - va) / 3}
        return bezier((a, va), (a + ha[1], va + ha[2]), (b + hb[1], vb + hb[2]), (b, vb), t)

    def SetKeyFrames(self, keys: dict[float, dict[Any, Any]], *a: Any) -> None:
        if self.comp.deaf:  # the Spline editor can lock a curve: handles are dropped
            keys = {k: {1: v[1]} for k, v in keys.items()}
            self.comp.deaf = self.comp.deaf and not self.comp.locked
        self.keys = {float(k): copy.deepcopy(v) for k, v in keys.items()}

    def GetKeyFrames(self) -> Any:
        if self.ID not in SPLINES:
            return {1: 0.0}
        ks = sorted(self.keys)
        out: dict[float, Any] = {}
        for n, k in enumerate(ks):
            row: dict[Any, Any] = {1: self.keys[k][1]}
            if n < len(ks) - 1:
                d, dv = ks[n + 1] - k, float(self.keys[ks[n + 1]][1]) - float(self.keys[k][1])
                row["RH"] = self.keys[k].get("RH") or {1: d / 3, 2: dv / 3}
            if n:
                d, dv = k - ks[n - 1], float(self.keys[k][1]) - float(self.keys[ks[n - 1]][1])
                row["LH"] = self.keys[k].get("LH") or {1: -d / 3, 2: -dv / 3}
            out[k] = row
        return out

    def DeleteKeyFrames(self, t: float, *a: Any) -> None:
        if len(self.keys) > 1:
            self.keys.pop(float(t), None)

    # --- settings files (Tool.SaveSettings(path) / LoadSettings(path)), only numbers and polylines, as measured on 21.2.0.6
    def save_text(self) -> str:
        rows = []
        for i, v in self.vals.items():
            key = i if i.isidentifier() else f'["{i}"]'
            if isinstance(v, (int, float)):
                rows.append(f"\t\t\t\t{key} = Input {{ Value = {v}, }},")
            elif isinstance(v, dict) and v and all(isinstance(p, dict) and "X" in p for p in v.values()):
                pts = ", ".join(f"{{ X = {p['X']}, Y = {p['Y']} }}" for p in v.values())
                rows.append(f"\t\t\t\t{key} = Input {{ Value = Polyline {{ Points = {{ {pts} }} }}, }},")
        for i, s in self.links.items():
            key = i if i.isidentifier() else f'["{i}"]'
            rows.append(f'\t\t\t\t{key} = Input {{\n\t\t\t\t\tSourceOp = "{s.Name}",\n\t\t\t\t\tSource = "Value",\n\t\t\t\t}},')
        inputs = "\n".join(rows)
        return f"{{\n\tTools = ordered() {{\n\t\t{self.Name} = {self.ID} {{\n\t\t\tInputs = {{\n{inputs}\n\t\t\t}},\n\t\t}},\n\t}}\n}}\n"

    def LoadSettings(self, path: str) -> bool:
        import re
        from pathlib import Path

        text = Path(path).read_text(encoding="utf-8")
        for m in re.finditer(r'(\["[^"]+"\]|\w+)\s*=\s*Input\s*\{\s*Value\s*=\s*Polyline\s*\{', text):
            key = m.group(1).strip('[]"')
            end = text.index("}, },", m.end()) if "}, }," in text[m.end() :] else len(text)
            pts = re.findall(r"X = (-?[\d.]+), Y = (-?[\d.]+)", text[m.end() : end])
            self.links.pop(key, None)
            self.vals[key] = {n: {"X": float(x), "Y": float(y)} for n, (x, y) in enumerate(pts, 1)}
        return True

    def press(self, button: str) -> None:
        track = self.links.get("Track")
        if track is None or not track.keys:
            raise RuntimeError("Resolve crashed: a track button was pressed while the Track spline had no key (forum t=240533)")
        last = self.comp.length - 1
        if button == "SetReferenceTimeToNow":
            self.vals["ReferenceTime"] = float(self.comp.CurrentTime)
            return
        ref = int(self.vals.get("ReferenceTime", self.comp.CurrentTime))
        frames = {"TrackToEnd": range(ref, last + 1), "TrackToStart": range(0, ref + 1), "TrackBidirectional": range(0, last + 1)}.get(
            button, range(0)
        )
        if self.vals.get("Pattern.Polygon"):
            track.keys = {float(f): {1: float(f)} for f in frames}

    def SaveSettings(self, path: str | None = None) -> Any:
        """Only what is different from the defaults, as Fusion saves it. With a path: the text of a .setting file."""
        if path is not None:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.save_text())
            return True
        start = DEFAULTS.get(self.ID, {})
        rows: dict[str, Any] = {i: {"__ctor": "Input", "Value": v} for i, v in self.vals.items() if v != start.get(i)}
        rows |= {i: {"__ctor": "Input", "SourceOp": src.Name, "Source": "Value"} for i, src in self.links.items()}
        rows |= {i: {"__ctor": "Input", "Expression": e} for i, e in self.expressions.items() if e}
        return {"Tools": {self.Name: {"__ctor": self.ID, "Inputs": rows}}}

    def ConnectInput(self, i: str, src: Any) -> bool:
        if src is None:
            self.links.pop(i, None)
        else:
            self.links[i] = src
        return True

    def __getattr__(self, name: str) -> Any:  # tool.Size is the input
        if name.startswith("_") or not name[:1].isupper():
            raise AttributeError(name)
        return None if name in MISSPELLED else FInput(self, name)

    def Delete(self) -> None:
        self.comp.tools.remove(self)
        for t in self.comp.tools:
            t.links = {k: v for k, v in t.links.items() if v is not self}


class Comp:
    def __init__(self, length: int = 120) -> None:
        self.tools: list[FTool] = []
        self.ran: list[str] = []
        self.locked = False
        self.deaf = False
        self.CurrentTime, self.length = 0.0, length
        self.active: Any = None
        self.group: list[Any] = []
        self.history: list[Any] = []
        self.AddTool("MediaOut").ConnectInput("Input", self.AddTool("MediaIn"))  # as in a new composition

    def GetAttrs(self) -> dict[str, Any]:
        return {
            "COMPN_GlobalStart": 0.0,
            "COMPN_GlobalEnd": float(self.length - 1),
            "COMPN_RenderStart": 0.0,
            "COMPN_RenderEnd": float(self.length - 1),
            "COMPN_CurrentTime": self.CurrentTime,
        }

    def SetAttrs(self, a: dict[str, Any]) -> None:
        if "COMPN_CurrentTime" in a:
            self.CurrentTime = float(a["COMPN_CurrentTime"])

    def Lock(self) -> None:
        self.locked = True

    def Unlock(self) -> None:
        self.locked = False

    def SetActiveTool(self, t: Any = None) -> bool:
        self.active = t
        return True

    def FindTool(self, name: str) -> Any:
        return next((t for t in self.tools if t.Name == name), None)

    def AddTool(self, reg: str, *a: Any) -> FTool:
        if reg == "Loader" and not self.locked:
            raise AssertionError("a file window would open and block Resolve")
        t = FTool(self, reg)
        if len(a) >= 3:
            t.pos = (a[1], a[2])
        if reg == "Dimension.PlanarTracker":  # a new one comes with its Track spline holding one key, as measured
            spline = FTool(self, "BezierSpline")
            spline.attrs["TOOLS_Name"] = f"{t.Name}Track"
            spline.keys = {0.0: {1: 0.0}}
            self.tools.append(spline)
            t.links["Track"] = spline
        if self.active is not None and len(a) < 3:
            t.ConnectInput("Input", self.active)
        self.tools.append(t)
        return t

    def GetToolList(self, selected: bool = False, reg: str = "") -> dict[int, FTool]:
        return dict(enumerate([t for t in self.tools if not reg or reg == t.ID], 1))

    # --- undo: a whole group at once
    def _state(self) -> Any:
        return [(t, dict(t.attrs), copy.deepcopy(t.vals), dict(t.links), copy.deepcopy(t.keys), dict(t.expressions)) for t in self.tools]

    def StartUndo(self, name: str) -> None:
        self.group.append(self._state())

    def EndUndo(self, keep: bool = True) -> None:
        state = self.group.pop()
        if not self.group:
            self.history.append(state)

    def DoAction(self, action: str, args: dict[str, Any]) -> Any:
        if action == "AddTool":
            return {"tool": self.AddTool(args["id"])}
        if action == "AddSetting":
            return {"tool": self.AddTool("Glow")}
        if action == "Comp_Undo":
            if self.history:
                self.tools = []
                for t, attrs, vals, links, keys, expr in self.history.pop():
                    t.attrs, t.vals, t.links, t.keys, t.expressions = attrs, vals, links, keys, expr
                    self.tools.append(t)
            elif self.tools:
                self.tools.pop()
            return {}
        return {} if action == "View_Show" else False  # False for an action that does not work here, as measured on 21.2.0.6

    def Execute(self, code: str) -> str:
        self.ran.append(code)
        if "AddTool" in code:  # the script runs a moment later, as measured
            import threading

            threading.Timer(0.4, lambda: self.AddTool("Blur")).start()
        return "ok"

    # --- a very simple picture: every Text+ that reaches MediaOut is a white block, as wide as its Size
    def draw(self, img: Image.Image, t: float) -> None:
        out = next((x for x in self.tools if x.ID == "MediaOut"), None)
        if out is not None and out.links.get("Input") is not None:
            self._draw(img, out.links["Input"], t, (1.0, 0.5, 0.5, 1.0))

    def _draw(self, img: Image.Image, tool: FTool, t: float, look: tuple[float, float, float, float]) -> None:
        size, cx, cy, blend = look
        w, h = img.size
        if tool.ID == "Transform":
            c = tool.GetInput("Center", t)
            if tool.links.get("Input") is not None:
                self._draw(img, tool.links["Input"], t, (size * tool.GetInput("Size", t), cx + c[1] - 0.5, cy + c[2] - 0.5, blend))
        elif tool.ID == "Merge":
            if tool.links.get("Background") is not None:
                self._draw(img, tool.links["Background"], t, look)
            if tool.links.get("Foreground") is not None:
                c = tool.GetInput("Center", t)
                self._draw(
                    img,
                    tool.links["Foreground"],
                    t,
                    (size * tool.GetInput("Size", t), cx + c[1] - 0.5, cy + c[2] - 0.5, blend * tool.GetInput("Blend", t)),
                )
        elif tool.ID == "Background":
            r = [tool.GetInput(f"TopLeft{x}", t) for x in ("Red", "Green", "Blue", "Alpha")]
            if r[3] > 0:
                img.paste(tuple(int(255 * max(0, min(1, v))) for v in r[:3]), (0, 0, w, h), Image.new("L", img.size, int(255 * r[3] * blend)))
        elif tool.ID == "MediaIn":  # the clip: a box in the middle, so that a zoom is visible
            bw, bh = w * size / 2, h * size / 2
            x, y = w * cx, h * (1 - cy)
            ImageDraw.Draw(img).rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], fill=(90, 90, 120))
        elif tool.ID == "TextPlus":
            text, s, c = str(tool.GetInput("StyledText", t) or ""), float(tool.GetInput("Size", t)) * size, tool.GetInput("Center", t)
            if text and s > 0:
                bw, bh = w * s * 0.5 * len(text), w * s * 0.7
                x, y = w * (cx + (c[1] - 0.5) * size), h * (1 - (cy + (c[2] - 0.5) * size))
                o = max(0.0, min(1.0, float(tool.GetInput("Opacity1", t)) * blend))
                color = tuple(int(255 * max(0, min(1, float(tool.GetInput(k, t))))) for k in ("Red1", "Green1", "Blue1"))
                layer = Image.new("L", img.size, 0)
                ImageDraw.Draw(layer).rectangle([x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2], fill=int(255 * o))
                img.paste(color, (0, 0, w, h), layer)
        elif tool.links.get("Input") is not None:
            self._draw(img, tool.links["Input"], t, look)
