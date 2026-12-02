# LIVE_TEST_REPORT

**NOT RUN.** Nothing here was checked on a real DaVinci Resolve yet. All tests so far use a stand-in for Resolve.

To run it, open an empty project named `MCP_TEST` in Resolve Studio, then:

    python scripts/integration_test.py --write --render --report docs/LIVE_TEST_REPORT.md

This replaces the file. Only results listed in it may be called "checked live" in the README and the changelog.
