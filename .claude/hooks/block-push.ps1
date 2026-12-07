$in = [Console]::In.ReadToEnd() | ConvertFrom-Json
$cmd = [string]$in.tool_input.command
$patterns = @(
  '\bgit(\s+(-c\s+\S+|-C\s+\S+|--?[\w-]+(=\S+)?))*\s+push\b',
  '\bgh\s+(pr\s+(create|merge)|release\s+(create|upload)|repo\s+create)\b',
  '\b(twine\s+upload|uv\s+publish|npm\s+publish|mcp-publisher\s+publish)\b',
  '\bgit\s+remote\s+(add|set-url)\b'
)
foreach ($p in $patterns) {
  if ($cmd -match $p) {
    [Console]::Error.WriteLine("Blocked by project rule R29: no push or publish. Write the command into docs/PUBLISH.md instead.")
    exit 2
  }
}
exit 0
