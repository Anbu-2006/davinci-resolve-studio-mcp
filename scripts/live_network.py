"""Fifth part of the live test: what needs the internet, and starting Resolve. Used by integration_test.py --network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# A short test clip of Big Buck Bunny, (c) Blender Foundation, CC-BY 3.0.
CLIP = "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/360/Big_Buck_Bunny_360_10s_1MB.mp4"
CREDIT = "Big Buck Bunny, (c) Blender Foundation, peach.blender.org, CC-BY 3.0"


async def network(run: Any) -> None:
    async def t(label: str, tool: str, check: Any = None, /, **args: Any) -> dict[str, Any]:
        return await run.test(label, tool, check, **args)

    def refused(label: str, tool: str, d: dict[str, Any], code: str) -> None:
        run.add(label, tool, (d.get("error") or {}).get("code") == code, d)

    await t("start Resolve: says that it runs already", "start_resolve", lambda d: d["launched"] is False)
    refused("download: refused without the rights", "fetch_media", await run.call("fetch_media", url=CLIP), "LICENSE_BLOCKED")
    refused(
        "download: refused from this computer's own network",
        "fetch_media",
        await run.call("fetch_media", url="http://127.0.0.1/x.mp4", rights_confirmed=True),
        "BAD_ARGUMENTS",
    )
    d = await run.call("fetch_media", url=CLIP, rights_confirmed=True, license="cc-by", attribution=CREDIT, wait_seconds=45)
    for _ in range(10):
        if not (d.get("job_id") and d.get("finished") is False):
            break
        d = await run.call("fetch_media", job_id=d["job_id"], wait_seconds=45)
    run.add("download: file and licence", "fetch_media", bool(d.get("ok")) and Path(str(d.get("file"))).is_file(), d)
    await t("licence list", "stock", None, action="licenses")
    await t("credits", "stock", lambda d: "Blender" in str(d), action="credits")
    refused("stock: refused without a key", "stock", await run.call("stock", action="search", provider="pexels", query="rain"), "DEPENDENCY_MISSING")
