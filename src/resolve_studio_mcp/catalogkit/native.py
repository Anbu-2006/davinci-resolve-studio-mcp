"""Blackmagic's own MCP server, described in our words (catalog kind native_mcp_tool)."""

# What each tool of Blackmagic's server does, in our own words. Their texts stay in .inventory/ and never go into docs/.
NATIVE_IN_OUR_WORDS = {
    "launch_resolve": "Starts Resolve and waits up to a minute for it.",
    "get_resolve_status": "Says whether Resolve is open and answers.",
    "get_whats_new": "Shows the list of changes between versions.",
    "get_scripting_api": "Gives the API file, whole or in part.",
    "search_scripting_api": "Searches the API file with a pattern.",
    "run_script": "Runs a Python script for Resolve with limited rights.",
    "run_script_unsafe": "Runs a Python script with full rights on this computer.",
    "get_scripting_docs": "Gives the developer documents, whole or by section.",
    "list_luts": "Lists the LUT and DCTL files.",
    "read_dctl": "Shows the text of a DCTL file.",
    "write_dctl": "Checks a DCTL and saves it in the server's own LUT folder.",
    "delete_lut_file": "Deletes a LUT or DCTL from the server's own LUT folder.",
    "generate_lut": "Makes a 3D LUT from a Python formula.",
    "list_extras_packages": "Lists the optional downloads and whether they are installed.",
    "install_extras_package": "Downloads optional packages; they can be several gigabytes.",
    "describe_grade": "Reads what is inside the nodes of a grade.",
    "get_image": "Gives one graded frame as a picture.",
    "get_thumbnails": "Gives many small frames in one picture.",
}
