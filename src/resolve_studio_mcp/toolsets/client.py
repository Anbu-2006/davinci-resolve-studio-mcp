"""core: the AI app on the other side. Can its AI see pictures, can it ask the person, how long does it wait."""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import selftest
from ..errors import need
from ..registry import tool
from .common import AsyncCtx
from .vision import Picture


@tool("core")
async def vision_selftest(
    a: AsyncCtx, size: Annotated[Literal["s", "m", "l"], Field(description="s = 800, m = 1600, l = 2576 pixels wide")] = "m"
) -> Any:
    """Eye test: can you see pictures from this server? Gives one picture with a code in large letters. Read the code and send it to
    confirm_selftest. Start with size s, then m, then l. Works without Resolve."""
    secret = selftest.code()
    data = selftest.draw(secret, selftest.SIZES[size])
    path = a.config.subdir("_mcp_vision") / "selftest" / f"selftest_{size}_{time.strftime('%Y%m%d-%H%M%S')}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    a.rt.selftest.open[secret] = {"client": a.client["key"], "size": size}
    return Picture(
        data,
        "image/png",
        size=size,
        width=selftest.SIZES[size],
        file=str(path),
        next="Read the six letters and digits in the picture and call confirm_selftest(code='...'). If you see no picture, do not guess: call "
        "confirm_selftest(code='', size='" + size + "'). You may open the file with another tool to look at it, but then the code does not count.",
    )


@tool("core")
async def confirm_selftest(
    a: AsyncCtx,
    code: Annotated[str, Field(max_length=20, description="The code you read in the picture itself; empty = there was no picture")] = "",
    size: Annotated[Literal["s", "m", "l"], Field(description="Only with an empty code: which size did not arrive")] = "m",
) -> dict[str, Any]:
    """Result of the eye test: send the code from vision_selftest. Remembers for this app whether pictures reach you, and the largest size."""
    asked = a.rt.selftest.open.pop(code.strip().upper(), None)
    protocol = a.client["protocol"]
    if asked is None or asked["client"] != a.client["key"]:
        need(
            not code.strip(), "NOT_FOUND", f"'{code}' is not a code this server showed.", "Look at the picture again, or call vision_selftest again."
        )
        row = a.rt.selftest.note(a.client["key"], size, False, protocol)
        return {
            "app": a.client["key"],
            "correct": False,
            **row,
            "next": "Pictures do not reach you. Read the numbers in the text of each answer, or open the saved file.",
        }
    row = a.rt.selftest.note(a.client["key"], asked["size"], True, protocol)
    bigger = {"s": "m", "m": "l"}.get(asked["size"])
    return {
        "app": a.client["key"],
        "correct": True,
        **row,
        "next": f"Now try vision_selftest(size='{bigger}')." if bigger else "This was the largest size.",
    }


@tool("advanced")
async def client_diag(a: AsyncCtx) -> dict[str, Any]:
    """Facts about the AI app: its name, the protocol version, and whether it can ask the person (elicitation), share folders (roots) or let
    the server ask the AI (sampling). Also the result of the eye test. Works without Resolve."""
    return {
        **a.client,
        "eye_test": a.rt.selftest.of(a.client["key"]) or "not done yet: call vision_selftest",
        "approval": "in the app" if a.client["elicitation"] else "a window on the computer with Resolve",
    }


@tool("core", gate="enable_diag", timeout=330)
async def slow_echo(
    a: AsyncCtx,
    seconds: Annotated[int, Field(ge=1, le=300)] = 30,
    progress: Annotated[bool, Field(description="Send signs of life during the synchronous test")] = True,
    background: Annotated[bool, Field(description="Queue a test wait and return at once; poll its job with jobs action=wait")] = False,
) -> dict[str, Any]:
    """Measures how long this app lets a synchronous tool run, or tests background jobs with background=true. Diagnostic tools only."""
    if background:
        q = a.rt.jobq
        argv = [sys.executable, "-I", "-c", "import sys, time; time.sleep(int(sys.argv[1]))", str(seconds)]
        job = await asyncio.to_thread(q.submit, "diagnostic", argv, {"cls": "io"}, "slow_echo", {"seconds": seconds}, created_by="slow_echo")
        return {"job": q.get(job), "asked_for": seconds, "next": f"jobs action=wait job={job} seconds=20"}
    t0 = time.monotonic()
    while (gone := time.monotonic() - t0) < seconds:
        if progress:
            await a.progress(gone, float(seconds), f"{gone:.0f} of {seconds} s")
        await asyncio.sleep(min(5.0, seconds - gone))
    return {"waited": round(time.monotonic() - t0, 1), "asked_for": seconds}


@tool("core", gate="enable_diag", offline=True)
async def diag_payload(
    a: AsyncCtx,
    kind: Literal["text", "images", "resource_link", "embedded_resource"],
    size: Annotated[
        int, Field(ge=1, le=3_200_000, description="text: characters (80,000 = about 20,000 tokens; 1,048,576 = 1 MB); images: 1 to 4")
    ] = 80_000,
) -> Any:
    """Sends a test answer of a known size or shape: measures what this AI app accepts (long text, 1-4 pictures in one answer, a
    resource link, an embedded resource). Only for tests: off unless the setting enable_diag_tools is on."""
    code = selftest.code()
    if kind == "text":
        line = "resolve-studio-mcp payload test, line of filler text. "
        body = (line * (size // len(line) + 1))[: max(0, size - 40)]
        return {
            "kind": "text",
            "characters": len(body) + 40,
            "text": body,
            "end_marker": f"END-{code}",
            "ask": "Quote end_marker if you received the whole answer.",
        }
    if kind == "images":
        need(size <= 4, "BAD_ARGUMENTS", "At most 4 pictures.", "Use size 1, 2 or 4.")
        codes = [selftest.code() for _ in range(size)]
        out = Picture(b"", "image/png", kind="images", sent=size, ask="Read the code in each picture you received, in order.")
        out.pictures = [(selftest.draw(c, 800), "image/png") for c in codes]
        a.rt.selftest.open.update({c: {"client": a.client["key"], "size": "payload"} for c in codes})
        return out
    path = a.config.output_dir / "diag" / f"RSMCP_payload_{code}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(selftest.draw(code, 800))
    out = Picture(b"", "image/png", kind=kind, file=str(path), ask="Say whether anything besides this text arrived, and what it shows.")
    if kind == "resource_link":
        out.links = [str(path)]
    else:
        out.embedded = [(path.as_uri(), f"Embedded test resource. Its code is {code}.")]
    return out
