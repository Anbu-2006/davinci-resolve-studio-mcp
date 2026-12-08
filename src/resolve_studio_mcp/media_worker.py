"""Runs in its own Python (the tools venv), because the packages it needs are large and may not fit the server's Python.

    python media_worker.py ACTION ARGS.json

Prints one JSON object. It imports nothing from this package, so it also works when the package is not installed there.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

FILLERS = {"um", "umm", "uh", "uhh", "erm", "er", "ah", "hmm", "mhm", "äh", "ähm", "euh"}


class Missing(Exception):
    pass


def need(module: str, package: str) -> Any:
    import importlib

    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise Missing(package) from exc


def stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _listen(fw: Any, a: dict[str, Any], device: str, kind: str) -> tuple[list[dict[str, Any]], Any]:
    model = fw.WhisperModel(a.get("model", "small"), device=device, compute_type=kind, local_files_only=not a.get("allow_download"))
    segments, info = model.transcribe(a["path"], language=a.get("language") or None, word_timestamps=True, vad_filter=True)
    out = []
    for s in segments:
        words = [{"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip(), "p": round(w.probability, 2)} for w in s.words or []]
        out.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip(), "words": words})
    return out, info


def transcribe(a: dict[str, Any]) -> dict[str, Any]:
    """Speech to text. If the graphics card cannot do it (missing driver files, too little memory), the processor does it."""
    fw = need("faster_whisper", "faster-whisper")
    wanted = (a.get("device", "auto"), a.get("compute_type", "default"))
    tries = [wanted] if wanted[0] == "cpu" else [wanted, ("cpu", "int8")]
    for n, (device, kind) in enumerate(tries):
        try:
            out, info = _listen(fw, a, device, kind)
            break
        except (RuntimeError, ValueError):  # the missing file is only noticed while listening, not when the model is loaded
            if n == len(tries) - 1:
                raise
    srt = Path(a["out_dir"]) / (Path(a["path"]).stem + ".srt")
    srt.write_text("".join(f"{n}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n\n" for n, s in enumerate(out, 1)), encoding="utf-8")
    return {"language": info.language, "seconds": round(info.duration, 2), "segments": out, "srt": str(srt), "ran_on": device}


def scenes(a: dict[str, Any]) -> dict[str, Any]:
    sd = need("scenedetect", "scenedetect")
    need("cv2", "scenedetect")
    found = sd.detect(a["path"], sd.ContentDetector(threshold=float(a.get("threshold", 27.0))))
    rows = [
        {"start": round(s.get_seconds(), 3), "end": round(e.get_seconds(), 3), "start_frame": s.get_frames(), "end_frame": e.get_frames()}
        for s, e in found
    ]
    return {"scenes": rows, "count": len(rows)}


def beats(a: dict[str, Any]) -> dict[str, Any]:
    lr = need("librosa", "librosa")
    y, sr = lr.load(a["path"], sr=22050, mono=True)
    tempo, frames = lr.beat.beat_track(y=y, sr=sr)
    times = [round(float(t), 3) for t in lr.frames_to_time(frames, sr=sr)]
    strength = lr.onset.onset_strength(y=y, sr=sr)
    strong = [round(float(strength[min(int(f), len(strength) - 1)]), 2) for f in frames]
    try:
        bpm = float(tempo)
    except TypeError:  # newer versions give a list
        bpm = float(tempo[0])
    return {"bpm": round(bpm, 1), "beats": times, "strength": strong, "seconds": round(len(y) / sr, 2)}


def faces(a: dict[str, Any]) -> dict[str, Any]:
    """Face boxes (0 to 1) a few times per second. MediaPipe if it is there, otherwise the simple detector of OpenCV."""
    cv2 = need("cv2", "mediapipe")
    cap = cv2.VideoCapture(a["path"])
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(fps / float(a.get("per_second", 2))))
    detector, name = None, ""
    try:
        import mediapipe as mp

        detector, name = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5), "mediapipe"
    except (ImportError, AttributeError):
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            raise Missing("mediapipe") from None
        name = "opencv"
    rows, n = [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if n % step == 0:
            ok, img = cap.retrieve()
            h, w = img.shape[:2]
            if detector is not None:
                res = detector.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
                boxes = [d.location_data.relative_bounding_box for d in res.detections or []]
                boxes = [{"x": b.xmin, "y": b.ymin, "w": b.width, "h": b.height} for b in boxes]
            else:
                found = cascade.detectMultiScale(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 1.1, 5)
                boxes = [{"x": x / w, "y": y / h, "w": bw / w, "h": bh / h} for x, y, bw, bh in found]
            rows.append({"t": round(n / fps, 3), "faces": [{k: round(float(v), 4) for k, v in b.items()} for b in boxes]})
        n += 1
    cap.release()
    if not rows:
        raise ValueError("no picture could be read from this file")
    return {"detector": name, "fps": round(fps, 3), "samples": rows, "with_faces": sum(bool(r["faces"]) for r in rows)}


def fetch(a: dict[str, Any]) -> dict[str, Any]:
    """Download one video with yt-dlp and make a file with a constant frame rate from it."""
    ytdlp = need("yt_dlp", "yt-dlp")
    folder = Path(a["folder"])
    options = {
        "outtmpl": str(folder / "%(title).80B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "format": "bv*[height<=2160]+ba/b",
        "merge_output_format": "mkv",
        "max_filesize": 8 * 1024**3,
        "logtostderr": True,
        **({"download_archive": a["archive"]} if a.get("archive") else {}),
    }
    with ytdlp.YoutubeDL(options) as y:
        info = y.extract_info(a["url"], download=True)
        if info.get("_type") == "playlist":
            raise ValueError("this address is a list of videos: give the address of one video")
        if not info.get("requested_downloads"):  # in the archive of this project: downloaded before
            return {"archived": True, "page": info.get("webpage_url"), "title": info.get("title")}
        got = Path(info["requested_downloads"][0]["filepath"])
    final = normalise(got, a)
    return {
        "file": str(final),
        "original": str(got),
        "title": info.get("title"),
        "author": info.get("uploader"),
        "page": info.get("webpage_url"),
        "site_license": info.get("license"),
        "seconds": info.get("duration"),
    }


def info(a: dict[str, Any]) -> dict[str, Any]:
    """The facts of one video and its thumbnail, without the video (yt-dlp --skip-download --write-info-json --write-thumbnail)."""
    ytdlp = need("yt_dlp", "yt-dlp")
    folder = Path(a["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    options = {"skip_download": True, "writeinfojson": True, "writethumbnail": True, "outtmpl": str(folder / "%(id)s.%(ext)s"), "noplaylist": True,
               "quiet": True, "no_warnings": True, "noprogress": True, "logtostderr": True}  # fmt: skip
    with ytdlp.YoutubeDL(options) as y:
        got = y.extract_info(a["url"], download=True)
    if got.get("_type") == "playlist":
        raise ValueError("this address is a list of videos: give the address of one video")
    thumb = next((p for p in folder.glob(f"{got.get('id')}.*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")), None)
    keys = (
        "id",
        "title",
        "channel",
        "channel_id",
        "channel_url",
        "uploader",
        "uploader_id",
        "uploader_url",
        "license",
        "duration",
        "webpage_url",
        "extractor",
    )
    return {**{k: got.get(k) for k in keys}, "thumbnail_file": str(thumb) if thumb else None}


def normalise(src: Path, a: dict[str, Any]) -> Path:
    fps = str(a.get("fps") or "")
    if not fps:
        res = subprocess.run(
            [a["ffprobe"], "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", str(src)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        fps = res.stdout.strip().rstrip(",") or "25"
        if fps in ("0/0", "0"):
            fps = "25"
    if a.get("codec") == "dnxhr":
        out = src.with_name(src.stem + "_cfr.mov")
        video = ["-c:v", "dnxhd", "-profile:v", "dnxhr_hq", "-pix_fmt", "yuv422p", "-c:a", "pcm_s16le"]
    else:
        out = src.with_name(src.stem + "_cfr.mp4")
        video = ["-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k"]
    cmd = [
        a["ffmpeg"],
        "-y",
        "-v",
        "error",
        "-i",
        str(src),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        f"fps={fps}",
        "-fps_mode",
        "cfr",
        *video,
        "-ar",
        "48000",
        str(out),
    ]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return out


def search(a: dict[str, Any]) -> dict[str, Any]:
    """Tutorial search by metadata only (yt-dlp 'ytsearchN:'): nothing is downloaded."""
    ytdlp = need("yt_dlp", "yt-dlp")
    n = max(1, min(10, int(a.get("max", 10))))
    options = {"extract_flat": True, "skip_download": True, "quiet": True, "no_warnings": True, "noprogress": True, "logtostderr": True}
    with ytdlp.YoutubeDL(options) as y:
        got = y.extract_info(f"ytsearch{n}:{a['query']}", download=False)
    rows = []
    for e in (got or {}).get("entries") or []:
        rows.append({"title": e.get("title"), "channel": e.get("channel") or e.get("uploader"), "seconds": e.get("duration"),
                     "date": e.get("upload_date"), "link": e.get("url") if str(e.get("url", "")).startswith("http") else f"https://www.youtube.com/watch?v={e.get('id')}",
                     "captions": None})  # fmt: skip
    return {"results": rows}


def captions(a: dict[str, Any]) -> dict[str, Any]:
    """The captions of one video as text lines (official first, else automatic). Files are deleted after reading (analysis only)."""
    ytdlp = need("yt_dlp", "yt-dlp")
    folder = Path(a["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    lang = a.get("language") or "en"
    options = {"skip_download": True, "writesubtitles": True, "writeautomaticsub": True, "subtitleslangs": [lang], "subtitlesformat": "vtt",
               "outtmpl": str(folder / "%(id)s.%(ext)s"), "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True, "logtostderr": True}  # fmt: skip
    with ytdlp.YoutubeDL(options) as y:
        got = y.extract_info(a["url"], download=True)
    files = sorted(folder.glob(f"{got.get('id')}*.vtt"))
    lines: list[str] = []
    for f in files[:1]:
        for row in f.read_text(encoding="utf-8", errors="replace").splitlines():
            row = re.sub(r"<[^>]+>", "", row).strip()
            if (
                row
                and "-->" not in row
                and not row.startswith(("WEBVTT", "Kind:", "Language:"))
                and not row.isdigit()
                and (not lines or lines[-1] != row)
            ):
                lines.append(row)
    for f in folder.glob(f"{got.get('id')}*"):
        f.unlink(missing_ok=True)  # analysis only: nothing of the tutorial is kept
    official = bool((got.get("subtitles") or {}).get(lang))
    return {"title": got.get("title"), "channel": got.get("channel") or got.get("uploader"), "link": got.get("webpage_url"),
            "seconds": got.get("duration"), "captions": "official" if official else ("automatic" if lines else "none"), "lines": lines[:1500]}  # fmt: skip


ACTIONS = {
    "transcribe": transcribe,
    "scenes": scenes,
    "beats": beats,
    "faces": faces,
    "fetch": fetch,
    "info": info,
    "search": search,
    "captions": captions,
}


def main(argv: list[str]) -> int:
    try:
        args = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        answer: dict[str, Any] = {"ok": True, "result": ACTIONS[argv[1]](args)}
    except Missing as exc:
        answer = {"ok": False, "code": "DEPENDENCY_MISSING", "message": f"The package {exc} is not installed in the tools Python."}
    except subprocess.CalledProcessError as exc:
        answer = {"ok": False, "code": "CALL_FAILED", "message": (exc.stderr or str(exc))[-400:]}
    except Exception as exc:  # noqa: BLE001
        answer = {"ok": False, "code": "CALL_FAILED", "message": f"{type(exc).__name__}: {exc}"[:400]}
    sys.stdout.write("\n" + json.dumps(answer, ensure_ascii=True) + "\n")
    return 0 if answer["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
