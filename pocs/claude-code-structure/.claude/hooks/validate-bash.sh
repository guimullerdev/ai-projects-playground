#!/usr/bin/env bash
# PreToolUse hook for the Bash tool (wired in .claude/settings.json).
#
# Claude Code sends the pending tool call as JSON on stdin. Exiting with 2
# blocks the command and shows stderr to Claude, which then explains the
# block instead of running it. Exit 0 lets the command through.
set -euo pipefail

input=$(cat)
if command -v jq >/dev/null 2>&1; then
  cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // ""')
else
  # jq is optional: the project already requires Node, so fall back to it.
  cmd=$(printf '%s' "$input" | node -e '
    let s = "";
    process.stdin.on("data", (d) => (s += d)).on("end", () => {
      try { process.stdout.write(JSON.parse(s).tool_input?.command ?? ""); } catch {}
    });')
fi

block() {
  echo "Blocked by .claude/hooks/validate-bash.sh: $1" >&2
  echo "Command: $cmd" >&2
  exit 2
}

# Recursive delete aimed at /, ~, *, . or .. (e.g. "rm -rf /", "rm -fr ~").
if [[ $cmd =~ (^|[[:space:];&|])rm[[:space:]]+-[[:alpha:]]*[rR][[:alpha:]]*[[:space:]]+(/|~|\*|\.\.?)(/?)([[:space:]]|$) ]]; then
  block "recursive delete of a root, home or wildcard path"
fi

# Force push rewrites shared history. --force-with-lease is still allowed.
if [[ $cmd =~ git[[:space:]]+push.*[[:space:]](--force|-f)([[:space:]]|$) ]]; then
  block "git push --force (use --force-with-lease if you really need it)"
fi

# Piping a downloaded script straight into a shell.
if [[ $cmd =~ (curl|wget)[^|]*\|[[:space:]]*(sudo[[:space:]]+)?(ba|z)?sh([[:space:]]|$) ]]; then
  block "piping a remote script into a shell"
fi

# Reading secrets. .env.example is a template with no real values, so it's fine.
if [[ $cmd =~ \.env([.][[:alnum:]_-]+)?([[:space:]\"\']|$) && ! $cmd =~ \.env\.example ]]; then
  block "reading .env files (secrets stay out of the conversation)"
fi

exit 0
