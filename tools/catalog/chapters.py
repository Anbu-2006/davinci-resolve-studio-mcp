"""Moved into the package (resolve_studio_mcp.catalogkit.chapters) so that every install can build its catalog; this name stays for the
scripts here, and it is the same module object, so a test that changes it changes the real one."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from resolve_studio_mcp.catalogkit import chapters as _real  # noqa: E402

sys.modules[__name__] = _real
