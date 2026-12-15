"""A fake DaVinci Resolve for tests. No Resolve needed.

Every object knows exactly the methods of its class (tests/fixtures/api_shape.json: names and argument counts only), checks
how many arguments it gets, and writes each call to App.log. SetX/GetX pairs remember values on their own; everything else
that matters has an explicit method below. `App.broken` makes methods lie or fail on purpose.
"""

from __future__ import annotations

import base64
import itertools
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .fake_fusion import Comp

SHAPE: dict[str, Any] = json.loads((Path(__file__).parent / "fixtures" / "api_shape.json").read_text(encoding="utf-8"))
# Documented arities added in Resolve 21.2.1; older tests hide these with App.missing.
SHAPE["ProjectManager"].update({"GetCurrentProjectLibrary": [0, 0], "GetProjectLibraryList": [0, 0], "SetCurrentProjectLibrary": [1, 1]})
SHAPE["TimelineItem"]["SetEnd"] = [1, 3]
SHAPE["TimelineItem"]["SetStart"] = [1, 3]  # 21.2.1
SHAPE["Timeline"].setdefault("GetItemsByUniqueIds", [1, 1])
SHAPE["Project"].setdefault("GetTimelineFromUniqueId", [1, 1])
SHAPE["Folder"].setdefault("SetName", [1, 1])  # 21.2.1
SHAPE["TimelineItem"].setdefault("DecomposeInPlace", [0, 1])  # 21.2.1
SHAPE["Project"].update({"GetRemoteRenderingWorkstations": [0, 0], "GetRenderJobRemoteWorkstation": [1, 1], "SetRenderJobRemoteWorkstation": [2, 2]})
CONSTANTS = {name: float(i) for i, name in enumerate(SHAPE["_constants"], 1)}
_ids = itertools.count(1)


class Fake:
    KIND = ""

    def __init__(self, app: App, name: str = "") -> None:
        self.app_, self.name, self.uid, self.state = app, name, f"u{next(_ids)}", {}

    def __getattribute__(self, attr: str) -> Any:
        kind = object.__getattribute__(self, "KIND")
        if attr.startswith("_") or attr not in SHAPE.get(kind, {}):
            return object.__getattribute__(self, attr)
        app = object.__getattribute__(self, "app_")
        if f"{kind}.{attr}" in app.missing:
            raise AttributeError(attr)
        low, high = SHAPE[kind][attr]
        try:
            fn = object.__getattribute__(self, attr)
        except AttributeError:

            def fn(*args: Any) -> Any:
                return object.__getattribute__(self, "_generic")(attr, args)

        def call(*args: Any) -> Any:
            if not low <= len(args) <= high:
                raise TypeError(f"{kind}.{attr} takes {low} to {high} arguments, got {len(args)}")
            app.log.append((f"{kind}.{attr}", args))
            how = app.broken.get(f"{kind}.{attr}")
            if how == "lie":  # says yes, does nothing
                return True
            if how == "refuse":
                return False
            if isinstance(how, Exception):
                raise how
            if callable(how):
                return how(*args)
            return fn(*args)

        return call

    def __dir__(self) -> list[str]:
        return [m for m in SHAPE.get(self.KIND, {}) if f"{self.KIND}.{m}" not in self.app_.missing] + ["name"]

    def _generic(self, name: str, args: tuple[Any, ...]) -> Any:
        if name == "GetName":
            return self.name
        if name == "SetName":
            self.name = args[0]
            return True
        if name == "GetUniqueId":
            return self.uid
        if name.startswith("Set") and args:
            key = (name[3:], args[:-1] if len(args) > 1 else ())
            old = self.state.get(key)
            self.state[key] = {**old, **args[-1]} if isinstance(old, dict) and isinstance(args[-1], dict) else args[-1]
            return True
        if name.startswith("Get"):
            key = (name[3:], args)
            if key in self.state:
                return self.state[key]
            if name.endswith("Status"):
                return {"JobStatus": "Fertig", "CompletionPercentage": 100, "Error": ""}
            if name.endswith(("List", "Presets", "Items", "Modes", "Albums", "Mattes", "Effects", "Packages")):
                return []
            if name.endswith(("Count", "Index", "Mode")):
                return 0
            return {} if name.endswith(("Settings", "Metadata", "Markers", "Properties", "Values", "Params", "InOut")) else None
        return False if name.startswith("Is") else True


class Marked(Fake):
    def _marks(self) -> dict[int, Any]:
        return self.state.setdefault("marks", {})

    def AddMarker(self, f: int, color: str, name: str, note: str, dur: int, data: str | None = None) -> bool:
        if f in self._marks():
            return False
        self._marks()[f] = {"color": color, "name": name, "note": note, "duration": dur, "customData": data or ""}
        return True

    def GetMarkers(self) -> dict[int, Any]:
        return dict(self._marks())

    def GetMarkerByCustomData(self, d: str) -> dict[str, Any]:
        return next((m for m in self._marks().values() if m["customData"] == d), {})

    def GetMarkerCustomData(self, f: int) -> str:
        return self._marks()[f]["customData"]

    def UpdateMarkerCustomData(self, f: int, d: str) -> bool:
        self._marks()[f]["customData"] = d
        return True

    def DeleteMarkerAtFrame(self, f: int) -> bool:
        return self._marks().pop(f, None) is not None

    def DeleteMarkersByColor(self, color: str) -> bool:
        for f in [f for f, m in self._marks().items() if color in ("All", m["color"])]:
            del self._marks()[f]
        return True

    def DeleteMarkerByCustomData(self, d: str) -> bool:
        for f in [f for f, m in self._marks().items() if m["customData"] == d]:
            del self._marks()[f]
        return True


class Flagged(Fake):
    def AddFlag(self, color: str) -> bool:
        self.state.setdefault("flags", []).append(color)
        return True

    def GetFlagList(self) -> list[str]:
        return list(self.state.get("flags", []))

    def ClearFlags(self, color: str) -> bool:
        self.state["flags"] = []
        return True

    def ClearClipColor(self) -> bool:
        self.state[("ClipColor", ())] = ""
        return True

    def GetClipColor(self) -> str:
        return self.state.get(("ClipColor", ()), "")


def frame_picture(opts: dict[str, Any], img: Image.Image | None = None) -> dict[str, Any]:
    img = img or Image.new("RGB", (320, 180), (200, 30, 30))
    img.save(opts["filePath"], quality=95)
    return {"success": True, "error": "", "width": img.width, "height": img.height}


def picture_of(tl: Timeline, frame: int, opts: dict[str, Any]) -> Image.Image:
    """A very simple picture of a timeline: a color per clip of the lowest track, then the titles above it."""
    edge = min(int(opts.get("maxDimension") or 320), 960)
    w, h = (
        (edge, edge * 9 // 16)
        if int(tl.settings.get("timelineResolutionWidth", 1920)) >= int(tl.settings.get("timelineResolutionHeight", 1080))
        else (edge * 9 // 16, edge)
    )
    img = Image.new("RGB", (w, h), (0, 0, 0))
    if isinstance(frame, list):  # thumbnails: the first one is enough
        frame = int(frame[0]) if frame else 0
    at = tl.GetStartFrame() + frame
    for lane in tl.tracks["video"]:
        for i in lane:
            if i.start <= at < i.start + i.frames and i.state.get(("ClipEnabled", ()), True):
                if i.clip is not None:
                    shade = 60 + sum(map(ord, i.name)) % 120
                    ImageDraw.Draw(img).rectangle([0, 0, w, h], fill=(shade, 30, 30))
                for comp in i.comps.values():
                    comp.draw(img, at - i.start)
    return img


class Clip(Marked, Flagged):
    KIND = "MediaPoolItem"

    def __init__(self, app: App, name: str, folder: Folder, kind: str = "Video") -> None:
        super().__init__(app, name)
        self.folder, self.props = folder, {"Type": kind, "Usage": "0", "Synced Audio": "", "Proxy": "None", "Duration": "00:00:10:00"}
        self.answer: Any = True

    def GetParentFolder(self) -> Folder:
        return self.folder

    def GetClipProperty(self, key: str | None = None) -> Any:
        return dict(self.props) if key is None else self.props.get(key, "")

    def SetClipProperty(self, key: str, value: Any) -> bool:
        self.props[key] = value
        return True

    def TranscribeAudio(self, *a: Any) -> Any:
        return self.answer

    def ExportFrame(self, frame: int, opts: dict[str, Any] | None = None) -> dict[str, Any]:
        return frame_picture(opts or {})

    ExportThumbnails = ExportFrame


class Folder(Fake):
    KIND = "Folder"

    def __init__(self, app: App, name: str, parent: Folder | None = None) -> None:
        super().__init__(app, name)
        self.parent, self.clips, self.subs = parent, [], []

    def GetParentFolder(self) -> Folder | None:
        return self.parent

    def GetClipList(self) -> list[Clip]:
        return list(self.clips)

    def GetSubFolderList(self) -> list[Folder]:
        return list(self.subs)

    def Export(self, path: str) -> bool:
        Path(path).write_text("drb")
        return True


class Graph(Fake):
    KIND = "Graph"

    def GetNumNodes(self) -> int:
        return 2

    def GetToolsInNode(self, i: int) -> list[str]:
        return ["Primary Balance"]

    def GetNodeEnabled(self, i: int) -> bool:
        return self.state.get(("NodeEnabled", (i,)), True)


class FxEffect(Fake):
    KIND = "Effect"

    def __init__(self, app: App, cat: str, fid: str) -> None:
        super().__init__(app, fid)
        self.cat, self.comp = cat, Comp() if cat == "fusion" else None
        self.state[("IsEnabled", ())] = True

    def GetInfo(self) -> dict[str, str]:
        return {"category": self.cat, "id": self.name, "name": self.name}

    def GetFusionComp(self) -> Any:
        return self.comp


class Graded(Flagged):
    def _setup(self) -> None:
        self.fx: list[FxEffect] = []
        self.comps: dict[str, Comp] = {"Composition 1": Comp()}
        self.graph, self.group, self.versions = Graph(self.app_), None, {0: ["Version 1"], 1: []}
        self.auto: bool | None = None

    def AddEffect(self, cat: str, fid: str) -> FxEffect:
        self.fx.append(FxEffect(self.app_, cat, fid))
        return self.fx[-1]

    def GetEffects(self, cat: str) -> list[FxEffect]:
        return [f for f in self.fx if f.cat == cat]

    def DeleteEffects(self, fx: list[FxEffect]) -> bool:
        self.fx = [f for f in self.fx if f not in fx]
        return True

    def GetNodeGraph(self, layer: int | None = None) -> Graph:
        return self.graph

    def SetCDL(self, cdl: dict[str, Any]) -> bool:
        self.state[("CDL", (cdl["NodeIndex"],))] = cdl
        return True

    def GetCDL(self, n: int) -> dict[str, Any]:
        return self.state.get(
            ("CDL", (n,)), {"NodeIndex": n, "Slope": "1.0 1.0 1.0", "Offset": "0.0 0.0 0.0", "Power": "1.0 1.0 1.0", "Saturation": 1.0}
        )

    def GetColorGroup(self) -> Any:
        return self.group

    def AssignToColorGroup(self, g: Any) -> bool:
        self.group = g
        return True

    def RemoveFromColorGroup(self) -> bool:
        self.group = None
        return True

    def AddVersion(self, name: str, vt: int = 0) -> bool:
        self.versions[vt].append(name)
        return True

    def GetVersionNameList(self, vt: int = 0) -> list[str]:
        return list(self.versions[vt])

    def GetCurrentVersion(self) -> dict[str, Any]:
        return {"versionName": "Version 1", "versionType": 0}

    def RenameVersionByName(self, old: str, new: str, vt: int = 0) -> bool:
        if old not in self.versions[vt]:
            return False
        self.versions[vt][self.versions[vt].index(old)] = new
        return True

    def DeleteVersionByName(self, name: str, vt: int = 0) -> bool:
        self.versions[vt].remove(name)
        return True

    def GetFusionCompCount(self) -> int:
        return len(self.comps)

    def GetFusionCompNameList(self) -> list[str]:
        return list(self.comps)

    def GetFusionCompByIndex(self, i: int) -> Any:
        return list(self.comps.values())[i - 1] if 0 < i <= len(self.comps) else None

    def GetFusionCompByName(self, n: str) -> Any:
        return self.comps.get(n)

    def AddFusionComp(self) -> Any:
        self.comps[f"Composition {len(self.comps) + 1}"] = made = Comp()
        return made

    def ImportFusionComp(self, path: str) -> Any:
        """Replaces the composition that is there, as measured on 21.2.0.6."""
        import re

        if not self.comps:
            self.AddFusionComp()
        name = next(iter(self.comps))
        comp = Comp()
        found = re.findall(r"(\w+) = ([A-Za-z]\w*) \{", Path(path).read_text(encoding="utf-8", errors="replace"))
        if found:
            comp.tools.clear()
            for tool, reg in found:
                if reg not in ("ordered", "Input"):
                    made = comp.AddTool(reg)
                    made.attrs["TOOLS_Name"] = tool
        self.comps[name] = comp
        return comp

    def ExportFusionComp(self, path: str, i: int) -> bool:
        comp = list(self.comps.values())[i - 1]
        inside = ", ".join(f"{x.attrs['TOOLS_Name']} = {x.attrs['TOOLS_RegID']} {{ }}" for x in comp.tools)
        Path(path).write_text("{ Tools = ordered() { " + inside + " } }")
        return True

    def DeleteFusionCompByName(self, n: str) -> bool:
        del self.comps[n]
        return True

    def ExportLUT(self, kind: float, path: str) -> bool:
        Path(path).write_text("lut")
        return True

    def ApplyAutoColor(self) -> bool:
        if isinstance(self, Item) and self.app_.page != "color":  # measured on 21.2.0.6: False on the Edit page, True on the Color page
            return False
        self.auto = True
        return True

    def GetAutoColorEnabled(self) -> bool | None:
        return self.auto

    def SetAutoColorEnabled(self, v: bool) -> bool:
        self.auto = v
        return True


class Item(Graded, Marked):
    KIND = "TimelineItem"

    def __init__(self, app: App, name: str, start: int, frames: int, clip: Clip | None, track: tuple[str, int]) -> None:
        super().__init__(app, name)
        self.start, self.frames, self.clip, self.track, self.linked = start, frames, clip, track, []
        self.src = 0
        self._setup()
        self.state[("ClipEnabled", ())] = True
        self.state[("Properties", ())] = {"ZoomX": 1.0, "Opacity": 100.0, "CompositeMode": 0.0}

    def GetStart(self, sub: bool = False) -> float:
        return self.start

    def GetEnd(self, sub: bool = False) -> float:
        return self.start + self.frames

    def SetEnd(self, frame: float, sub: bool = False, update_linked_items: bool = True) -> bool:
        self.frames = int(frame - self.start)
        return self.frames > 0

    def SetStart(self, frame: float, sub: bool = False, update_linked_items: bool = True) -> bool:
        end = self.start + self.frames  # 21.2.1: trims the start edge, the end stays
        self.start, self.frames = int(frame), int(end - frame)
        return self.frames > 0

    def GetDuration(self, sub: bool = False) -> float:
        return self.frames

    def DecomposeInPlace(self, linked: bool = False) -> bool:
        """21.2.1: the compound clip makes room for the clips inside it (two here)."""
        lane = self.app_.project.current.tracks[self.track[0]][self.track[1] - 1]
        if self not in lane or self.frames < 2:
            return False
        half = self.frames // 2
        lane.remove(self)
        lane += [
            Item(self.app_, f"{self.name} {n}", self.start + at, size, self.clip, self.track)
            for n, (at, size) in enumerate([(0, half), (half, self.frames - half)], 1)
        ]
        return True

    def GetMediaPoolItem(self) -> Any:
        return self.clip

    def CopyAttributes(self, targets: list[Item], options: dict[str, Any]) -> bool:
        return self.app_.GetCurrentPage() == "edit"  # as measured on 21.2.0.6

    def GetTrackTypeAndIndex(self) -> list[Any]:
        return list(self.track)

    def GetType(self) -> str:
        return self.track[0]

    def GetSourceStartFrame(self) -> int:
        return self.src

    def GetLinkedItems(self) -> list[Any]:
        return [x for x in self.linked if x.uid]

    def SetLeftOffset(self, v: float, *a: Any) -> bool:
        by = int(v - (self.state.get(("LeftOffset", ())) or 0))
        for i in [self, *self.linked]:  # linked sound goes along, as measured on 21.2.0.6
            i.start, i.frames, i.src = i.start + by, i.frames - by, i.src + by
            i.state[("LeftOffset", ())] = v
        return True

    def SetRightOffset(self, v: float, *a: Any) -> bool:
        by = int(v - (self.state.get(("RightOffset", ())) or 0))
        for i in [self, *self.linked]:
            i.frames -= by
            i.state[("RightOffset", ())] = v
        return True

    def GetPosition(self, sub: bool = False) -> dict[str, Any]:
        return {"trackType": self.track[0], "trackIndex": self.track[1], "startFrame": self.start}

    def SetPosition(self, p: dict[str, Any], *a: Any) -> bool:
        new = (self.track[0], p.get("trackIndex", self.track[1]))
        for tl in self.app_.project.timelines:
            lanes = tl.tracks[self.track[0]]
            if new != self.track and self in lanes[self.track[1] - 1]:
                lanes[self.track[1] - 1].remove(self)
                lanes[new[1] - 1].append(self)
        self.start, self.track = int(p.get("startFrame", self.start)), new
        return True

    def SetColorOutputCache(self, v: bool) -> bool:
        self.state["cc"] = v
        return True

    def GetIsColorOutputCacheEnabled(self) -> bool:
        return self.state.get("cc", False)

    def SetFusionOutputCache(self, v: float) -> bool:
        self.state["fc"] = v
        return True

    def GetIsFusionOutputCacheEnabled(self) -> Any:
        return self.state.get("fc", 0)

    def AddTransition(self, o: dict[str, Any]) -> Any:
        own = {"Glitch": ("fusion",), "Cross Dissolve": ("simple", "fusion"), "Cross Fade 0 dB": ("audio",)}  # as measured
        if o.get("category") not in own.get(o["type"], ("simple",)):
            return None
        return Item(self.app_, o["type"], self.start, o.get("duration", 24), None, self.track)

    def AddTake(self, clip: Clip, *a: Any) -> bool:
        self.state.setdefault("takes", []).append(clip)
        return True

    def GetTakesCount(self) -> int:
        return len(self.state.get("takes", []))

    def GetTakeByIndex(self, i: int) -> dict[str, Any]:
        return {"mediaPoolItem": self.state["takes"][i - 1], "startFrame": 0, "endFrame": 10}

    def AnalyzeAudioLevels(self, s: str) -> dict[str, float]:
        return {"TruePeak": -1.0, "Integrated": -23.0}

    def ExportFrame(self, f: int, opts: dict[str, Any] | None = None) -> dict[str, Any]:
        return frame_picture(opts or {})

    ExportThumbnails = ExportFrame


class Photo(Graded):
    KIND = "PhotoAlbumItem"

    def __init__(self, app: App, name: str) -> None:
        super().__init__(app, name)
        self._setup()

    def ExportFrame(self, opts: dict[str, Any] | None = None) -> dict[str, Any]:
        return frame_picture(opts or {})


class PhotoAlbum(Fake):
    KIND = "PhotoAlbum"

    def __init__(self, app: App, name: str, photos: list[Photo]) -> None:
        super().__init__(app, name)
        self.photos, self.graph = photos, Graph(app)

    def GetPhotoList(self) -> list[Photo]:
        return list(self.photos)

    def GetCurrentItem(self) -> Any:
        return self.photos[0] if self.photos else None

    def GetNodeGraph(self) -> Graph:
        return self.graph

    def DeletePhotos(self, p: list[Photo]) -> bool:
        self.photos = [x for x in self.photos if x not in p]
        return True

    def GrabAllStills(self) -> list[Any]:
        return [Still(self.app_)]

    def ExportThumbnails(self, n: list[int], opts: dict[str, Any] | None = None) -> dict[str, Any]:
        return frame_picture(opts or {})


class Timeline(Marked):
    KIND = "Timeline"

    def __init__(self, app: App, name: str) -> None:
        super().__init__(app, name)
        self.tracks: dict[str, list[list[Item]]] = {"video": [[]], "audio": [[]], "subtitle": []}
        self.settings = {"useCustomSettings": "0", "timelineFrameRate": 24.0, "timelineResolutionWidth": "1920"}
        self.tc, self.start_tc, self.graph, self.selected = "01:00:00:00", "01:00:00:00", Graph(app), []

    def GetIsEnabled(self) -> bool:
        return self.state.get(("IsEnabled", ()), True)

    def SetIsEnabled(self, on: bool) -> bool:
        self.state[("IsEnabled", ())] = on
        if not on and self.app_.project.current is self:  # no timeline is open then, as measured on 21.2.0.6
            self.app_.project.current = None
        return True

    def GetStartFrame(self) -> int:
        return 86400

    def GetEndFrame(self) -> int:
        return max([86400, *(i.start + i.frames for t in self.tracks["video"] for i in t)])

    def GetStartTimecode(self) -> str:
        return self.start_tc

    def GetCurrentTimecode(self) -> str:
        return self.tc

    def SetCurrentTimecode(self, tc: str) -> bool:
        self.tc = tc
        fps = round(float(self.settings.get("timelineFrameRate") or 24))
        h, m, s, f = (int(x) for x in tc.replace(";", ":").split(":"))
        last = self.GetEndFrame() - 1
        if self.app_.page == "color" and ((h * 60 + m) * 60 + s) * fps + f > last:
            # measured on 21.2.1.7: on the Color page the playhead stops on the last frame, not one after it
            sec, fr = divmod(last, fps)
            self.tc = f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}:{fr:02d}"
        return True

    def GetTrackCount(self, t: str) -> int:
        return len(self.tracks[t])

    def GetItemsByUniqueIds(self, ids: list[str]) -> list[Item | None]:
        have = {i.GetUniqueId(): i for tt in self.tracks.values() for track in tt for i in track}
        return [have.get(u) for u in ids]  # same order, None where there is no match (21.2.1 API file)

    def GetItemListInTrack(self, t: str, i: int) -> list[Item]:
        return list(self.tracks[t][i - 1])

    def GetTrackName(self, t: str, i: int) -> str:
        return self.state.get(("TrackName", (t, i)), f"{t} {i}")

    def GetIsTrackEnabled(self, t: str, i: int) -> bool:
        return self.state.get(("TrackEnable", (t, i)), True)

    def GetIsTrackLocked(self, t: str, i: int) -> bool:
        return self.state.get(("TrackLock", (t, i)), False)

    def AddTrack(self, t: str, sub: str | None = None) -> bool:
        self.tracks[t].append([])
        return True

    def DeleteTrack(self, t: str, i: int) -> bool:
        self.tracks[t].pop(i - 1)
        return True

    def GetSettings(self) -> dict[str, Any]:
        return dict(self.settings)

    def SetSettings(self, s: dict[str, Any]) -> bool:
        if self.settings["useCustomSettings"] == "1" or "useCustomSettings" in s:  # ignored otherwise, as in Resolve
            self.settings.update(s)
        return True

    def GetCurrentVideoItem(self) -> Any:
        return self.tracks["video"][0][0] if self.tracks["video"][0] else None

    def GetSelectedClips(self) -> list[Item]:
        return list(self.selected)

    def DeleteClips(self, items: list[Item], ripple: bool = False) -> bool:
        for lanes in self.tracks.values():
            for lane in lanes:
                lane[:] = [i for i in lane if i not in items]
        for i in items:
            i.uid = None  # a deleted object no longer answers
        return True

    def SetClipsLinked(self, items: list[Item], on: bool) -> bool:
        for i in items:
            i.linked = [x for x in items if x is not i] if on else []
        return True

    def MoveItems(self, items: list[Item], p: dict[str, Any], *a: Any) -> bool:
        """The leftmost goes to the place, the others keep their distance, as measured on 21.2.0.6."""
        by = int(p["startFrame"]) - min(i.start for i in items)
        for i in items:
            i.start += by
            if "trackIndex" in p:
                i.SetPosition({"trackIndex": p["trackIndex"]})
        return True

    def _new(self, name: str, frames: int = 48) -> Item:
        it = Item(self.app_, name, self.GetEndFrame(), frames, None, ("video", 1))
        self.tracks["video"][0].append(it)
        return it

    def CreateCompoundClip(self, items: list[Item], info: Any = None) -> Item:
        return self._new("Compound Clip 1")

    def CreateFusionClip(self, items: list[Item]) -> Item:
        return self._new("Fusion Clip 1")

    def _insert(self, name: str, frames: int = 48) -> Item:
        """On video track 1 at the playhead: cuts the clip there and pushes later clips back, as measured on 21.2.0.6."""
        h, m, s, f = (int(x) for x in self.tc.replace(";", ":").split(":"))
        rate = round(float(self.settings.get("timelineFrameRate") or 24))  # the timeline's own rate (it was 24 for every timeline)
        at = min(((h * 60 + m) * 60 + s) * rate + f, self.GetEndFrame())
        lane = self.tracks["video"][0]
        for i in list(lane):
            if i.start < at < i.start + i.frames:
                lane.append(Item(self.app_, i.name, at + frames, i.start + i.frames - at, i.clip, ("video", 1)))
                i.frames = at - i.start
            elif i.start >= at:
                i.start += frames
        marks = self.state.get("inout")
        if marks:  # in and out marks set the length, as measured on 21.2.0.6
            frames = marks["video"]["out"] - marks["video"]["in"] + 1
        it = Item(self.app_, name, at, frames, None, ("video", 1))
        for comp in it.comps.values():
            comp.length = frames
            for t in [x for x in comp.tools if x.ID == "MediaIn"]:
                t.Delete()
        lane.append(it)
        lane.sort(key=lambda x: x.start)
        return it

    def GetMarkInOut(self) -> dict[str, Any]:
        return dict(self.state.get("inout") or {})

    def SetMarkInOut(self, i: int, o: int, kind: str = "all") -> bool:
        both = {k: {"in": i, "out": o} for k in ("video", "audio")}
        self.state["inout"] = both if kind == "all" else {**(self.state.get("inout") or {}), kind: {"in": i, "out": o}}
        return True

    def ClearMarkInOut(self, kind: str = "all") -> bool:
        self.state["inout"] = None
        return True

    def InsertTitleIntoTimeline(self, n: str) -> Item | None:
        return self._insert(n) if n != "No Such Title" else None

    InsertGeneratorIntoTimeline = InsertFusionGeneratorIntoTimeline = InsertOFXGeneratorIntoTimeline = InsertTitleIntoTimeline

    def InsertFusionCompositionIntoTimeline(self) -> Item:
        return self._insert("Fusion Composition")

    def InsertFusionTitleIntoTimeline(self, n: str) -> Item | None:
        if n == "No Such Title":
            return None
        it = self._insert(n)
        comp = it.comps["Composition 1"]
        if n.startswith("RSMCP "):  # one macro with published inputs, the tools inside are hidden
            comp.AddTool("RSMCP_" + n[6:].replace(" ", ""))
        else:
            text = comp.AddTool("TextPlus")
            text.attrs["TOOLS_Name"] = "Template"
            comp.FindTool("MediaOut1").ConnectInput("Input", text)
            text.vals["StyledText"] = "Custom Title"
        return it

    def DuplicateTimeline(self, name: str) -> Timeline:
        t = Timeline(self.app_, name)
        t.tracks["video"] = [
            [Item(self.app_, i.name, i.start, i.frames, i.clip, ("video", n)) for i in lane] for n, lane in enumerate(self.tracks["video"], 1)
        ]
        self.app_.project.timelines.append(t)
        self.app_.project.current = t
        return t

    def GetNodeGraph(self) -> Graph:
        return self.graph

    def GrabStill(self) -> Any:
        self.app_.gallery.current.stills.append(Still(self.app_))
        return self.app_.gallery.current.stills[-1]

    def GrabAllStills(self, where: int) -> list[Any]:
        return [self.GrabStill()]

    def Export(self, path: str, kind: float, sub: float) -> bool:
        assert isinstance(kind, float) and isinstance(sub, float), "Export needs constants"
        Path(path).write_text("x")
        return True

    def ImportIntoTimeline(self, path: str, o: Any = None) -> bool:
        self._new("from aaf")
        return True

    def GetNormalizeAudioModes(self) -> list[str]:
        return ["EBU R128", "Sample Peak Program"]

    def ExportFrame(self, f: int, opts: dict[str, Any] | None = None) -> dict[str, Any]:
        return frame_picture(opts, picture_of(self, f, opts))

    ExportThumbnails = ExportFrame

    def GetCurrentClipThumbnailImage(self) -> dict[str, Any]:
        return {"width": 2, "height": 2, "format": "RGB 8 bit", "data": base64.b64encode(bytes(12)).decode()}


class Still(Fake):
    KIND = "GalleryStill"


class Album(Fake):
    KIND = "GalleryStillAlbum"

    def __init__(self, app: App, name: str) -> None:
        super().__init__(app, name)
        self.stills: list[Still] = []

    def GetStills(self) -> list[Still]:
        return list(self.stills)

    def GetLabel(self, s: Still) -> str:
        return s.name

    def SetLabel(self, s: Still, label: str) -> bool:
        s.name = label
        return True

    def ImportStills(self, paths: list[str]) -> bool:
        self.stills += [Still(self.app_) for _ in paths]
        return True

    def DeleteStills(self, s: list[Still]) -> bool:
        self.stills = [x for x in self.stills if x not in s]
        return True

    def ExportStills(self, s: list[Still], folder: str, prefix: str, fmt: str) -> bool:
        if self.app_.gallery_visible:
            for n, _ in enumerate(s):
                (Path(folder) / f"{prefix}_{n}.{fmt}").write_text("x")
        return self.app_.gallery_visible


class Gallery(Fake):
    KIND = "Gallery"

    def __init__(self, app: App) -> None:
        super().__init__(app)
        self.current = Album(app, "Stills 1")
        self.albums, self.power = [self.current], [Album(app, "PowerGrade 1")]

    def GetAlbumName(self, a: Album) -> str:
        return a.name

    def SetAlbumName(self, a: Album, n: str) -> bool:
        a.name = n
        return True

    def GetCurrentStillAlbum(self) -> Album:
        return self.current

    def SetCurrentStillAlbum(self, a: Album) -> bool:
        self.current = a
        return True

    def GetGalleryStillAlbums(self) -> list[Album]:
        return list(self.albums)

    def GetGalleryPowerGradeAlbums(self) -> list[Album]:
        return list(self.power)

    def CreateGalleryStillAlbum(self) -> Album:
        self.albums.append(Album(self.app_, "Stills 2"))
        return self.albums[-1]

    def CreateGalleryPowerGradeAlbum(self) -> Album:
        self.power.append(Album(self.app_, "PowerGrade 2"))
        return self.power[-1]


class Group(Fake):
    KIND = "ColorGroup"

    def GetClipsInTimeline(self, tl: Any = None) -> list[Any]:
        return []

    def GetPhotosInPhotoAlbum(self, a: Any = None) -> list[Any]:
        return []

    def GetPreClipNodeGraph(self) -> Graph:
        return Graph(self.app_)

    GetPostClipNodeGraph = GetPreClipNodeGraph


class Storage(Fake):
    KIND = "MediaStorage"

    def GetMountedVolumeList(self) -> list[str]:
        return ["C:\\"]

    def AddTimelineMattesToMediaPool(self, paths: list[str]) -> list[Clip]:
        return [Clip(self.app_, p, self.app_.project.pool.cur) for p in paths]

    def GetFileList(self, p: str) -> list[str]:
        return [f"{p}/a.mov"]

    def AddItemListToMediaPool(self, infos: list[dict[str, Any]]) -> list[Clip]:
        pool = self.app_.project.pool
        here = {c.props.get("File Path") for c in pool.cur.clips if c.name.endswith(".wav")}  # measured: the same sound file again gives nothing
        infos = [i for i in infos if i["media"] not in here]
        out = [Clip(self.app_, Path(i["media"]).name, pool.cur) for i in infos if not i["media"].endswith(".xyz")]
        for c, i in zip(out, infos, strict=False):
            c.props["File Path"] = i["media"]
        pool.cur.clips += out
        return out


class FakeWindow:
    """Stands in for the screen: the tests never touch a real one."""

    open_dialog = ""
    in_front = True
    log: list[Any] = []  # noqa: RUF012
    on_choose: Any = None
    handle = 1

    @staticmethod
    def picture(handle: int) -> Any:
        """A made-up picture of Resolve's window (grey panels), for the screen tools."""
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (1600, 900), (40, 40, 40))
        ImageDraw.Draw(img).rectangle((0, 504, 1600, 873), fill=(60, 60, 80))
        return img

    def to_front(self) -> None:
        from resolve_studio_mcp.errors import need

        need(FakeWindow.in_front, "UI_NOT_FOREGROUND", "Resolve is not the window in front.", "Click on Resolve once.")

    def no_dialog(self) -> None:
        from resolve_studio_mcp.errors import need

        need(not FakeWindow.open_dialog, "RESOLVE_BUSY", "A window of Resolve is open.", "Close it.")

    def dialogs(self) -> list[tuple[int, str]]:
        return [(1, FakeWindow.open_dialog)] if FakeWindow.open_dialog else []

    def press(self, combo: str) -> None:
        FakeWindow.log.append(combo)

    def list_menu(self, path: list[str]) -> list[dict[str, Any]]:
        return [{"name": "Razor", "enabled": True}]

    def front(self) -> bool:
        return FakeWindow.in_front

    over: list[str] = []  # noqa: RUF012

    def covered_by(self) -> list[str]:
        return list(FakeWindow.over)

    def shot(self, path: Path) -> Path:
        Image.new("RGB", (320, 180), ((len(FakeWindow.log) % 2) * 200,) * 3).save(path)
        return path

    def point_click(self, x: float, y: float, double: bool = False) -> None:
        FakeWindow.log.append(("click", x, y, double))

    def drag(self, *place: float) -> None:
        FakeWindow.log.append(("drag", *place))

    def scroll(self, x: float, y: float, amount: int) -> None:
        FakeWindow.log.append(("scroll", amount))

    def type_text(self, text: str) -> None:
        FakeWindow.log.append(("type", text))

    def find_named(self, query: str, limit: int) -> list[dict[str, Any]]:
        return [{"name": query, "kind": "Button", "x": 0.5, "y": 0.5}]

    def choose(self, path: list[str]) -> None:
        FakeWindow.log.append(tuple(path))
        if FakeWindow.on_choose:
            FakeWindow.on_choose()


class Pool(Fake):
    KIND = "MediaPool"

    def __init__(self, app: App) -> None:
        super().__init__(app)
        self.root = Folder(app, "Master")
        self.cur, self.selected = self.root, []

    def GetRootFolder(self) -> Folder:
        return self.root

    def GetCurrentFolder(self) -> Folder:
        return self.cur

    def SetCurrentFolder(self, f: Folder) -> bool:
        self.cur = f
        return True

    def AddSubFolder(self, parent: Folder, name: str) -> Folder:
        parent.subs.append(Folder(self.app_, name, parent))
        return parent.subs[-1]

    def DeleteFolders(self, fs: list[Folder]) -> bool:
        for f in fs:
            f.parent.subs.remove(f)
        return True

    def GetSelectedClips(self) -> list[Clip]:
        return list(self.selected)

    def ImportMedia(self, infos: list[dict[str, Any]]) -> list[Clip]:
        out = [Clip(self.app_, Path(i["FilePath"]).name, self.cur) for i in infos]
        self.cur.clips += out
        return out

    def ImportFolderFromFile(self, p: str, s: str | None = None) -> bool:
        return True

    def DeleteClips(self, clips: list[Clip]) -> bool:
        for c in clips:
            c.folder.clips.remove(c)
        return True

    def MoveClips(self, clips: list[Clip], target: Folder) -> bool:
        for c in clips:
            c.folder.clips.remove(c)
            target.clips.append(c)
            c.folder = target
        return True

    def ExportMetadata(self, p: str, clips: Any = None) -> bool:
        Path(p).write_text("csv")
        return True

    def CreateEmptyTimeline(self, name: str, tc: str | None = None) -> Timeline:
        t = Timeline(self.app_, name)
        self.app_.project.timelines.append(t)
        self.app_.project.current = t
        return t

    def CreateTimelineFromClips(self, name: str, infos: list[dict[str, Any]]) -> Timeline:
        t = self.CreateEmptyTimeline(name)
        self.AppendToTimeline(infos)
        return t

    def AppendToTimeline(self, infos: list[dict[str, Any]]) -> list[Item]:
        tl, out = self.app_.project.current, []
        for i in infos:
            frames = i["endFrame"] - i["startFrame"] if "startFrame" in i else 240  # endFrame is not used, as measured on 21.2.0.6
            own = float(i["mediaPoolItem"].props.get("FPS") or 0) if hasattr(i["mediaPoolItem"], "props") else 0.0
            if own:  # source frames become timeline frames: 450 at 30 fps arrive as 360 on a 24 fps timeline (measured on 21.2.0.6)
                frames = round(frames * float(tl.settings.get("timelineFrameRate") or 24) / own)
            lane = "audio" if i.get("mediaType") == 2 else "video"
            it = Item(
                self.app_, i["mediaPoolItem"].name, i.get("recordFrame", tl.GetEndFrame()), frames, i["mediaPoolItem"], (lane, i.get("trackIndex", 1))
            )
            it.src = i.get("startFrame", 0)
            there = tl.tracks[lane][i.get("trackIndex", 1) - 1]
            overlap = any(x.start < it.start + it.frames and it.start < x.start + x.frames for x in there)  # dropped without a word, as in Resolve
            if self.app_.broken.get("drop_appends") != "yes" and not overlap:
                there.append(it)
            out.append(it)
        return out

    def DeleteTimelines(self, ts: list[Timeline]) -> bool:
        for t in ts:
            self.app_.project.timelines.remove(t)
        return True

    def ImportTimelineFromFile(self, p: str, o: Any = None) -> Timeline:
        t = self.CreateEmptyTimeline((o or {}).get("timelineName", "Imported"))
        if not p.endswith("empty.otio"):
            t._new("shot")
        return t

    def CreateMulticamClip(self, clips: list[Clip], o: dict[str, Any]) -> list[Clip]:
        return [Clip(self.app_, "Multicam", self.cur)]

    def CreateStereoClip(self, a: Clip, b: Clip) -> Clip | None:
        if any(c.props["Type"] == "Audio" or c.name.endswith(".wav") for c in (a, b)):  # it is for 3D pictures, as measured on 21.2.0.6
            return None
        return Clip(self.app_, "Stereo", self.cur)

    def AutoSyncAudio(self, clips: list[Clip], s: dict[str, Any]) -> bool:
        for c in clips:
            c.props["Synced Audio"] = "yes"
        return True

    def CreateEmptyPhotoAlbum(self, name: str) -> PhotoAlbum:
        self.app_.project.albums.append(PhotoAlbum(self.app_, name, []))
        return self.app_.project.albums[-1]

    def CreatePhotoAlbumFromPhotos(self, name: str, clips: list[Clip]) -> PhotoAlbum:
        a = self.CreateEmptyPhotoAlbum(name)
        a.photos = [Photo(self.app_, c.name) for c in clips]
        return a

    def DeletePhotoAlbums(self, albums: list[PhotoAlbum]) -> bool:
        for a in albums:
            self.app_.project.albums.remove(a)
        return True


class Project(Fake):
    KIND = "Project"

    def __init__(self, app: App, name: str) -> None:
        super().__init__(app, name)
        self.pool, self.current = Pool(app), Timeline(app, "Main")
        self.timelines, self.albums = [self.current], [PhotoAlbum(app, "Album 1", [Photo(app, "p1.jpg")])]
        self.settings = {
            "timelineFrameRate": 24.0,
            "timelineResolutionWidth": "1920",
            "timelineResolutionHeight": "1080",
            "colorScienceMode": "davinciYRGB",
        }
        self.jobs: list[dict[str, Any]] = []
        self.render: dict[str, Any] = {}
        self.groups: list[Group] = []
        self.rendering = 0

    def GetMediaPool(self) -> Pool:
        return self.pool

    def GetGallery(self) -> Gallery:
        return self.app_.gallery

    def GetCurrentTimeline(self) -> Timeline | None:
        return self.current

    def SetCurrentTimeline(self, t: Timeline) -> bool:
        if t.state.get(("IsEnabled", ())) is False:  # as measured on 21.2.0.6
            return False
        self.current = t
        return True

    def GetTimelineCount(self) -> int:
        return len(self.timelines)

    def GetTimelineFromUniqueId(self, u: str) -> Timeline | None:
        return next((t for t in self.timelines if t.GetUniqueId() == u), None)

    def GetTimelineByIndex(self, i: int) -> Timeline:
        return self.timelines[i - 1]

    def GetPhotoAlbumCount(self) -> int:
        return len(self.albums)

    def GetPhotoAlbumByIndex(self, i: int) -> PhotoAlbum:
        return self.albums[i - 1]

    def GetCurrentPhotoAlbum(self) -> PhotoAlbum | None:
        return self.albums[0] if self.albums else None

    def GetSettings(self) -> dict[str, Any]:
        return dict(self.settings)

    def SetSettings(self, s: dict[str, Any]) -> bool:
        if "timelineFrameRate" in s and self.current and self.current.GetCurrentVideoItem():
            return False  # locked once there are clips
        self.settings.update(s)
        return True

    def GetColorGroupsList(self) -> list[Group]:
        return list(self.groups)

    def AddColorGroup(self, n: str) -> Group:
        self.groups.append(Group(self.app_, n))
        return self.groups[-1]

    def DeleteColorGroup(self, g: Group) -> bool:
        self.groups.remove(g)
        return True

    def GetRenderPresetList(self) -> list[str]:
        return ["H.264 Master", "YouTube - 1080p"]

    def LoadRenderPreset(self, n: str) -> bool:
        return n in self.GetRenderPresetList()

    def GetRenderFormats(self) -> dict[str, str]:
        return {"MP4": "mp4", "QuickTime": "mov"}

    def GetCurrentRenderFormatAndCodec(self) -> dict[str, str]:
        return self.state.get("fc", {"format": "mov", "codec": "ProRes422HQ"})

    def SetCurrentRenderFormatAndCodec(self, f: str, c: str) -> bool:
        self.state["fc"] = {"format": f, "codec": c}
        return True

    def SetRenderSettings(self, s: dict[str, Any]) -> bool:
        if s.get("CustomName") == "":
            return False
        self.render.update(s)
        return True

    def AddRenderJob(self) -> str:
        if not self.render.get("TargetDir"):
            return ""
        jid = f"job{next(_ids)}"
        self.jobs.append(
            {
                "JobId": jid,
                "RenderJobName": jid,
                "TimelineName": self.current.name,
                "TargetDir": self.render["TargetDir"],
                "OutputFilename": self.render.get("CustomName", "out") + ".mp4",
            }
        )
        return jid

    def GetRenderJobList(self) -> list[dict[str, Any]]:
        return list(self.jobs)

    def GetRemoteRenderingWorkstations(self) -> list[str]:
        return ["render-node-1"]

    def DeleteRenderJob(self, jid: str) -> bool:
        self.jobs = [j for j in self.jobs if j["JobId"] != jid]
        return True

    def DeleteAllRenderJobs(self) -> bool:
        self.jobs = []
        return True

    def StartRendering(self, ids: list[str], inter: bool = False) -> bool:
        self.rendering = self.app_.render_steps
        for j in self.jobs:
            if j["JobId"] in ids:
                Path(j["TargetDir"], j["OutputFilename"]).write_bytes(b"video")
        return self.app_.broken.get("start_returns") != "False"

    def IsRenderingInProgress(self) -> bool:
        if self.app_.broken.get("render_stuck"):
            return self.rendering > 0
        self.rendering = max(0, self.rendering - 1)
        return self.rendering > 0

    def GetRenderJobStatus(self, jid: str) -> dict[str, Any]:
        return {"JobStatus": "Rendern" if self.rendering else "Fertig", "CompletionPercentage": 50 if self.rendering else 100}

    def ExportCurrentFrameAsStill(self, path: str) -> bool:
        Image.new("RGB", (3840, 2160), (10, 120, 60)).save(path)
        return True

    def GenerateSpeech(self, s: dict[str, Any], tc: str | None = None) -> Any:
        return Clip(self.app_, "speech.wav", self.pool.cur)


class PM(Fake):
    KIND = "ProjectManager"

    def __init__(self, app: App) -> None:
        super().__init__(app)
        self.names, self.folder = ["MCP_TEST", "Client film"], ""
        self.database = {"DbType": "Disk", "DbName": "Scratch"}
        self.library = {"ProjectLibraryType": "Local", "ProjectLibraryName": "Scratch"}

    def GetCurrentDatabase(self) -> dict[str, str]:
        return self.database.copy()

    def GetDatabaseList(self) -> list[dict[str, str]]:
        return [self.GetCurrentDatabase()]

    def SetCurrentDatabase(self, info: dict[str, str]) -> bool:
        self.database = info.copy()
        return True

    def GetCurrentProjectLibrary(self) -> dict[str, str]:
        return self.library.copy()

    def GetProjectLibraryList(self) -> list[dict[str, str]]:
        return [self.GetCurrentProjectLibrary()]

    def SetCurrentProjectLibrary(self, info: dict[str, str]) -> bool:
        self.library = info.copy()
        return True

    def GetCurrentProject(self) -> Project | None:
        return self.app_.project

    def GetProjectListInCurrentFolder(self) -> list[str]:
        return list(self.names)

    def CreateProject(self, n: str, p: str | None = None) -> Project | None:
        if n in self.names:
            return None
        self.names.append(n)
        self.app_.project = Project(self.app_, n)
        return self.app_.project

    def LoadProject(self, n: str) -> Project | None:
        if n not in self.names:
            return None
        self.app_.project = Project(self.app_, n)
        return self.app_.project

    def CloseProject(self, p: Project) -> bool:
        self.app_.project = None
        return True

    def DeleteProject(self, n: str) -> bool:
        self.names.remove(n)
        return True

    def ImportProject(self, p: str, n: str | None = None) -> bool:
        self.names.append(n)
        return True

    RestoreProject = ImportProject

    def ExportProject(self, n: str, p: str, w: bool = True) -> bool:
        Path(p).write_text("drp")
        return True

    def ArchiveProject(self, n: str, p: str, *a: Any) -> bool:
        Path(p).write_text("dra")
        return True


NEWLINE = chr(10)


class App(Fake):
    KIND = "Resolve"

    def __init__(self, project: str = "MCP_TEST", product: str = "DaVinci Resolve Studio") -> None:
        self.log: list[tuple[str, tuple[Any, ...]]] = []
        self.broken: dict[str, Any] = {}
        self.missing: set[str] = set()
        self.key_presets = {
            "H.264 Master": "",
            "Mine": NEWLINE.join(("editBladeRazor := Ctrl+B", "markFlagClearAll :=", "other := Ctrl+Alt+Shift+F12", "resolveQuit :=", "")),
        }
        self.keys_now = "Mine"
        self.gallery_visible, self.render_steps, self.page, self.product = True, 3, "edit", product
        super().__init__(self, "Resolve")
        self.gallery, self.pm = Gallery(self), PM(self)
        self.project: Project | None = None
        self.project = Project(self, project)
        root = self.project.pool.root
        day = Folder(self, "Day 1", root)
        root.subs.append(day)
        root.clips += [Clip(self, "A.mov", root), Clip(self, "B.mov", root), Clip(self, "sound.wav", root, "Audio")]
        day.clips.append(Clip(self, "C.mov", day))
        root.clips.append(Clip(self, "words.srt", root, "Subtitle"))
        self.project.pool.AppendToTimeline(
            [{"mediaPoolItem": root.clips[0]}, {"mediaPoolItem": root.clips[1]}, {"mediaPoolItem": root.clips[2], "mediaType": 2}]
        )
        self.project.current.selected = [self.project.current.tracks["video"][0][0]]
        self.log.clear()

    def __getattr__(self, name: str) -> Any:
        if name in CONSTANTS and name not in self.__dict__.get("missing", ()):
            return CONSTANTS[name]
        raise AttributeError(name)

    def GetProjectManager(self) -> PM:
        return self.pm

    def GetMediaStorage(self) -> Storage:
        return Storage(self)

    def GetProductName(self) -> str:
        return self.product

    def GetVersionString(self) -> str:
        return "21.2.0.6"

    def GetVersion(self) -> list[Any]:
        return [21, 2, 0, 6, ""]

    def GetCurrentPage(self) -> str:
        return self.page

    def OpenPage(self, p: str) -> bool:
        self.page = p
        return True

    def GetEffectsList(self, m: str | None = None) -> list[dict[str, str]]:
        return [{"category": "ofx", "id": "glow.id", "name": "Glow"}, {"category": "fusion", "id": "blur.id", "name": "Blur"}]

    def ValidateDCTL(self, src: str) -> str | None:
        return "syntax error" if "BAD" in src else None

    def GetCurrentKeyboardPreset(self) -> str:
        return self.keys_now

    def GetKeyboardPresetList(self) -> list[str]:
        return list(self.key_presets)

    def ImportKeyboardPreset(self, path: str, name: str | None = None) -> bool:
        self.key_presets[name or "x"] = Path(path).read_text(encoding="utf-8")
        self.keys_now = name or "x"  # an imported preset is in use at once, as measured on 21.2.0.6
        return True

    def LoadKeyboardPreset(self, name: str) -> bool:
        if name in self.key_presets:
            self.keys_now = name
        return name in self.key_presets

    def DeleteKeyboardPreset(self, name: str) -> bool:
        return self.key_presets.pop(name, None) is not None

    def ExportKeyboardPreset(self, n: str, p: str) -> bool:
        Path(p).write_text(self.key_presets.get(n, ""), encoding="utf-8")
        return n in self.key_presets

    def ExportLayoutPreset(self, n: str, p: str) -> bool:
        Path(p).write_text("x")
        return True

    def Fusion(self) -> Any:
        names = ("AddTool", "Comp_Undo", "View_Show", "Comp_Motion_Blur", "App_Quit", "RunScript", "Comp_Save", "License_Deactivate")
        acts = {n: type("Action", (), {"ID": x, "Name": x})() for n, x in enumerate(names, 1)}
        manager = type("Manager", (), {"GetActions": lambda s: acts})()
        comp = lambda s: self.project.current.GetCurrentVideoItem().comps["Composition 1"]  # noqa: E731
        fonts = type(
            "FontManager", (), {"GetFontList": lambda s: {"Open Sans": {"Regular": "C:/Windows/Fonts/OpenSans.ttf"}}, "ScanDir": lambda s: True}
        )()
        return type(
            "FusionApp", (), {"GetCurrentComp": comp, "ActionManager": manager, "FontManager": fonts, "FindReg": lambda s, x: x == "PerturbNumber"}
        )()
