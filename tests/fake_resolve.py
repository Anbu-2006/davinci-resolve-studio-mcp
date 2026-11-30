"""A small stateful fake of Resolve. Only what the server calls; behaviours can be broken on purpose per test."""
import itertools
import tempfile
from pathlib import Path

from resolve_studio_mcp import indexer
from resolve_studio_mcp.config import Config
from resolve_studio_mcp.index import CapabilityIndex
from resolve_studio_mcp.runtime import Runtime

_ids = itertools.count(1)
HERE = Path(__file__).parent


class Named:
    def __init__(self, name):
        self.name, self.uid = name, f"u{next(_ids)}"

    def GetName(self):
        return self.name

    def SetName(self, n):
        self.name = n
        return True

    def GetUniqueId(self):
        return self.uid


class Input:
    def __init__(self, tool, name):
        self.tool, self.name = tool, name

    def GetConnectedOutput(self):
        src = self.tool.links.get(self.name)
        return type("Out", (), {"GetTool": lambda s: src})() if src else None

    def GetAttrs(self):
        return {"INPS_ID": self.name, "INPS_Name": self.name, "INPS_DataType": "Number"}


class Tool:
    def __init__(self, comp, reg):
        self.comp, self.attrs = comp, {"TOOLS_Name": f"{reg}1", "TOOLS_RegID": reg}
        self.vals, self.keys, self.links, self.ignore = {}, {}, {}, set()

    def GetAttrs(self):
        return dict(self.attrs)

    def SetAttrs(self, a):
        self.attrs.update(a)

    def SetInput(self, i, v, t=None):
        assert not self.comp.locked, "value written under Lock()"
        if i in self.ignore:
            return
        (self.vals if t is None else self.keys.setdefault(i, {})).__setitem__(i if t is None else t, v)

    def GetInput(self, i, t=None):
        return self.vals.get(i) if t is None else self.keys.get(i, {}).get(t)

    def GetInputList(self):
        return {1: Input(self, "Size"), 2: Input(self, "StyledText")}

    def AddModifier(self, i, m):
        return True

    def ConnectInput(self, i, src):
        self.links[i] = src
        setattr(self, i, Input(self, i))
        return True

    def Delete(self):
        self.comp.tools.remove(self)


class Comp:
    def __init__(self):
        self.tools, self.locked = [], False

    def Lock(self):
        self.locked = True

    def Unlock(self):
        self.locked = False

    def AddTool(self, reg, *a):
        t = Tool(self, reg)
        self.tools.append(t)
        return t

    def GetToolList(self, sel):
        return dict(enumerate(self.tools, 1))


class Effect:
    def __init__(self, cat, eid):
        self.cat, self.eid, self.on = cat, eid, True
        self.comp = Comp() if cat == "fusion" else None

    def GetInfo(self):
        return {"category": self.cat, "id": self.eid}

    def GetIsEnabled(self):
        return self.on

    def SetIsEnabled(self, v):
        self.on = v
        return True

    def GetFusionComp(self):
        return self.comp


class Graph:
    def __init__(self):
        self.lut, self.label = {}, {}

    def GetNumNodes(self):
        return 1

    def SetLUT(self, i, p):
        self.lut[i] = p
        return True

    def GetLUT(self, i):
        return self.lut.get(i, "")

    def SetNodeLabel(self, i, v):
        self.label[i] = v
        return True

    def GetNodeLabel(self, i):
        return self.label.get(i, "")

    def ApplyGradeFromDRX(self, p, mode, al=False):
        return True


class Item(Named):
    def __init__(self, name, start=0, end=24):
        super().__init__(name)
        self.s, self.e, self.fx, self.cdl, self.comps, self.graph = start, end, [], {}, [Comp()], Graph()
        self.silence_calls = 0

    def GetStart(self):
        return self.s

    def GetEnd(self):
        return self.e

    def GetEffects(self, cat):
        return [f for f in self.fx if f.cat == cat]

    def AddEffect(self, cat, eid):
        f = Effect(cat, eid)
        self.fx.append(f)
        return f

    def DeleteEffects(self, fx):
        self.fx = [f for f in self.fx if f not in fx]
        return True

    def SetCDL(self, c):
        self.cdl[c["NodeIndex"]] = c
        return True

    def GetCDL(self, i):
        return self.cdl.get(i, {"Slope": "1 1 1", "Offset": "0 0 0", "Power": "1 1 1", "Saturation": 1.0})

    def GetNodeGraph(self, layer=None):
        return self.graph

    def GetFusionCompCount(self):
        return len(self.comps)

    def GetFusionCompByIndex(self, i):
        return self.comps[i - 1] if i <= len(self.comps) else None

    def SmartReframe(self):
        return True

    def AddFusionComp(self):
        self.comps.append(Comp())
        return self.comps[-1]

    def ExportFrame(self, f, o):
        return Timeline.ExportFrame(self, f, o)

    def RippleDeleteSilence(self, o=None):
        self.silence_calls += 1
        return True

    def AnalyzeAudioLevels(self, s):
        return {"TruePeak": -3.0, "Integrated": -23.0}


class Clip(Named):
    type = "Video"
    transcribe_result = True

    def GetClipProperty(self, k):
        return self.type if k == "Type" else getattr(self, "props", {}).get(k, "")

    def SetClipProperty(self, k, v):
        self.props = {**getattr(self, "props", {}), k: v}
        return True

    def TranscribeAudio(self, sp=None):
        return self.transcribe_result

    def AnalyzeForSlate(self, c):
        self.slate = c
        return True


class Folder(Named):
    def __init__(self, name):
        super().__init__(name)
        self.clips, self.subs = [], []

    def GetClipList(self):
        return self.clips

    def GetSubFolderList(self):
        return self.subs


class Timeline(Named):
    def __init__(self, name):
        super().__init__(name)
        self.video, self.markers, self.settings = [], {}, {"useCustomSettings": "0"}
        self.tc, self.set_log, self.drop_name = "01:00:00:00", [], False

    def SetName(self, n):
        if not self.drop_name:
            self.name = n
        return True

    def GetTrackCount(self, t):
        return 1 if t == "video" else 0

    def GetTrackName(self, t, i):
        return f"{t}{i}"

    def GetItemListInTrack(self, t, i):
        return list(self.video) if t == "video" else []

    def GetStartFrame(self):
        return 0

    def GetEndFrame(self):
        return sum(i.e - i.s for i in self.video)

    def GetMarkers(self):
        return dict(self.markers)

    def AddMarker(self, f, c, n, note, d, cd=None):
        if f in self.markers:
            return False
        self.markers[f] = {"color": c, "name": n, "note": note, "duration": d, "customData": cd}
        return True

    def DeleteMarkerAtFrame(self, f):
        return self.markers.pop(f, None) is not None

    def GetSettings(self):
        return dict(self.settings)

    def SetSettings(self, s):
        self.set_log.append(dict(s))
        if self.settings["useCustomSettings"] != "1" and "useCustomSettings" not in s:
            return True  # silently ignored, like the real thing
        self.settings.update(s)
        return True

    def GetCurrentTimecode(self):
        return self.tc

    def SetCurrentTimecode(self, t):
        self.tc = t
        return True

    def DuplicateTimeline(self, n):
        t = Timeline(n)
        t.video = [Item(i.name, i.s, i.e) for i in self.video]
        self.project.timelines.append(t)
        t.project = self.project
        return t

    def InsertFusionTitleIntoTimeline(self, n):
        it = Item(n)
        it.comps[0].AddTool("TextPlus")
        self.video.append(it)
        return it

    def CreateSubtitlesFromAudio(self, s=None):
        return True

    def DetectSceneCuts(self):
        return True

    def NormalizeAudioLevel(self, i, o):
        return True

    def GetNormalizeAudioModes(self):
        return ["Sample Peak Program"]

    def Export(self, f, t, s):
        assert isinstance(t, float) and isinstance(s, float)
        Path(f).write_text("x")
        return True

    def ExportFrame(self, f, o):
        Path(o["filePath"]).write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
        return {"success": True, "width": 16, "height": 9}


class Pool:
    def __init__(self, project):
        self.p, self.root, self.drop_append = project, Folder("Master"), False
        self.cur = self.root

    def GetRootFolder(self):
        return self.root

    def GetCurrentFolder(self):
        return self.cur

    def SetCurrentFolder(self, f):
        self.cur = f
        return True

    def CreateEmptyTimeline(self, n):
        if any(t.name == n for t in self.p.timelines):
            return None
        t = Timeline(n)
        t.project = self.p
        self.p.timelines.append(t)
        return t

    def AppendToTimeline(self, infos):
        out = [Item(i["mediaPoolItem"].name, i["startFrame"], i["endFrame"] + 1) for i in infos]
        if self.drop_append:
            return out  # claims success, places nothing
        self.p.cur.video += out
        return out

    def ImportMedia(self, infos):
        out = [Clip(Path(i["FilePath"]).name) for i in infos]
        self.cur.clips += out
        return out

    def CreateMulticamClip(self, c, o):
        return [Clip("multicam")]


class Project(Named):
    def __init__(self, name):
        super().__init__(name)
        self.timelines, self.jobs, self.settings, self.status = [], [], {"timelineFrameRate": 24.0}, {}
        self.cur = Timeline("Main")
        self.cur.project = self
        self.timelines.append(self.cur)
        self.pool, self.started, self.jobs_deleted = Pool(self), [], 0

    def GetTimelineCount(self):
        return len(self.timelines)

    def GetTimelineByIndex(self, i):
        return self.timelines[i - 1]

    def GetCurrentTimeline(self):
        return self.cur

    def SetCurrentTimeline(self, t):
        self.cur = t
        return True

    def GetMediaPool(self):
        return self.pool

    def GetSettings(self):
        return dict(self.settings)

    def SetSettings(self, s):
        self.settings.update(s)
        return True

    def GetRenderJobList(self):
        return self.jobs

    def SetRenderSettings(self, s):
        self.render = s
        return s.get("CustomName") != ""

    def AddRenderJob(self):
        self.jobs.append({"JobId": "j1", "TargetDir": self.render["TargetDir"], "OutputFilename": "o.mov"})
        return "j1"

    def DeleteAllRenderJobs(self):
        self.jobs_deleted += 1
        return True

    def GetRenderJobStatus(self, j):
        return {"JobStatus": "Concluso", "CompletionPercentage": 100}

    def IsRenderingInProgress(self):
        return False

    def StartRendering(self, ids, inter=False):
        self.started.append(ids)
        return True

    def GetRenderPresetList(self):
        return ["H.264 Master"]

    def GetColorGroupsList(self):
        return []

    def GetTranscribeAudioStatus(self):
        return self.status

    GetSmartReframeStatus = GetDetectSceneCutsStatus = GetTranscribeAudioStatus
    GetAnalyzeForSlateStatus = GetCreateSubtitlesFromAudioStatus = GetTranscribeAudioStatus


class PM:
    def __init__(self, project):
        self.project, self.exports, self.deleted, self.imported = project, [], [], []

    def GetCurrentProject(self):
        return self.project

    def ExportProject(self, n, p, w=True):
        Path(p).write_text("drp")
        self.exports.append(p)
        return True

    def ImportProject(self, p, n=None):
        self.imported.append(n)
        return True

    def DeleteProject(self, n):
        self.deleted.append(n)
        return True

    def GetProjectListInCurrentFolder(self):
        return ["TEST"]


class App:
    EXPORT_OTIO, EXPORT_NONE, MARKER_BLUE = 1.0, 2.0, 3.0

    def __init__(self, project="TEST", product="DaVinci Resolve Studio"):
        self.pm, self.product, self.dctl_error = PM(Project(project)), product, None

    def GetProjectManager(self):
        return self.pm

    def GetProductName(self):
        return self.product

    def GetVersionString(self):
        return "21.2.0"

    def GetCurrentPage(self):
        return "edit"

    def GetEffectsList(self, m=None):
        return [{"category": "fusion", "id": "Blur", "name": "Blur"}, {"category": "ofx", "id": "x.Glow", "name": "Glow"}]

    def ValidateDCTL(self, src):
        return self.dctl_error


def make_index(tmp):
    """Build an index from the synthetic stub plus tiny synthetic docs."""
    s = Path(tmp) / "Developer" / "Scripting"
    f = Path(tmp) / "Developer" / "Fusion"
    d = Path(tmp) / "Developer" / "DaVinciCTL"
    for p in (s, f, d):
        p.mkdir(parents=True, exist_ok=True)
    (s / "DaVinciResolveScript.pyi").write_text((HERE / "fixtures" / "synthetic_stub.pyi").read_text(encoding="utf-8"))
    (s / "README.md").write_text("# Guide\nintro\n## Markers\nUse AddMarker(frame) to mark a spot.\n")
    (s / "CHANGELOG.md").write_text("## 21.2\nAdded:\n- Added Timeline.DetectSceneCuts\n")
    (d / "README.txt").write_text("Basics\n------\nA DCTL is a small program.\n")
    (f / "FusionToolReference.md").write_text(
        "# Conventions\nUse IDs.\n\n## Text+ (`TextPlus`)\n\nMakes text.\n\n| Control | ID | Type | Default |\n|---|---|---|---|\n"
        "| Size | `Size` | Number | 0.08 |\n")
    paths = {"app": Path(tmp) / "app", "developer": Path(tmp) / "Developer", "scripting": s, "fusion_docs": f,
             "lib": Path(tmp) / "none"}
    return CapabilityIndex(indexer.build_index(paths))


def make_runtime(tmp=None, app=None, **cfg):
    tmp = tmp or tempfile.mkdtemp(prefix="rsmcp_test_")
    app = app or App()
    config = Config(output_dir=Path(tmp) / "out", cache_dir=Path(tmp) / "cache", **cfg)
    rt = Runtime(config, make_index(tmp), lambda: app)
    return rt, app
