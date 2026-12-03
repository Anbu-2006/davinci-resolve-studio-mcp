"""Can the AI behind this app see pictures? A picture with a secret code, and a note of what came back. One entry per app."""

from __future__ import annotations

import io
import json
import secrets
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

SIZES = {"s": 800, "m": 1600, "l": 2576}  # longest side in pixels
LETTERS = "ACDEFHJKLMNPRTUVWXY34679"  # no look-alikes
BARS = [(192, 192, 192), (192, 192, 0), (0, 192, 192), (0, 192, 0), (192, 0, 192), (192, 0, 0), (0, 0, 192)]
UNSURE = 1600


def code() -> str:
    return "".join(secrets.choice(LETTERS) for _ in range(6))


def font(size: int) -> Any:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow before 10.1
        return ImageFont.load_default()


def draw(secret: str, edge: int) -> bytes:
    """A PNG: the code in large letters, color bars, and the size of the picture."""
    w, h = edge, edge * 9 // 16
    img = Image.new("RGB", (w, h), (24, 26, 32))
    d = ImageDraw.Draw(img)
    for n, color in enumerate(BARS):
        d.rectangle([w * n // 7, h * 7 // 10, w * (n + 1) // 7, h], fill=color)
    big = font(w // 7)
    box = d.textbbox((0, 0), secret, font=big)
    d.text(((w - box[2] + box[0]) / 2 - box[0], h * 0.33 - (box[3] - box[1]) / 2 - box[1]), secret, font=big, fill=(255, 255, 255))
    d.text((w // 50, h // 50), f"{w} x {h} pixels", font=font(max(14, w // 60)), fill=(150, 220, 255))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


class Seen:
    """What was measured, per app, in a file of the data folder."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.open: dict[str, dict[str, Any]] = {}  # code -> {client, size}

    def all(self) -> dict[str, Any]:
        try:
            return dict(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return {}

    def of(self, client: str) -> dict[str, Any]:
        return dict(self.all().get(client, {}))

    def note(self, client: str, size: str, reached: bool, protocol: str = "") -> dict[str, Any]:
        rows = self.all()
        row = rows.get(client, {"tried": {}})
        row["tried"][size] = reached
        good = [s for s in SIZES if row["tried"].get(s)]
        row |= {"pictures_reach_the_ai": bool(good), "largest": good[-1] if good else None, "largest_pixels": SIZES[good[-1]] if good else 0}
        row |= {"protocol": protocol or row.get("protocol", ""), "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        rows[client] = row
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        return row

    def edge(self, client: str) -> int:
        """The longest side for pictures in this app."""
        return int(self.of(client).get("largest_pixels") or UNSURE)
