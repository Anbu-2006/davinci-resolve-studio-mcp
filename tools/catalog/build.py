"""Build the catalog (the code is in resolve_studio_mcp.catalogkit.build, shipped with the server).

python tools/catalog/build.py            # from the API file only
python tools/catalog/build.py --live     # also ask the running Resolve (project MCP_TEST, reads only)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from resolve_studio_mcp.catalogkit import build as _real  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(_real.main())
sys.modules[__name__] = _real
