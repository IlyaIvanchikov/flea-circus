#!/bin/sh
# Forwards one Claude Code hook event to the Flea Circus server, so a permission prompt shows on the
# dog at once instead of never (the transcript does not record open permission dialogs).
# Registered by install-hooks.py as an async hook: it never blocks Claude and always exits 0.
# Only the fields the server uses are sent; tool output and file contents never leave this script.
token_file="$HOME/.config/flea-circus/hook-token"
if [ ! -r "$token_file" ] || ! command -v jq >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
  cat >/dev/null  # server never started, or jq/curl missing: drop the event quietly
  exit 0
fi
jq -c '{session_id, hook_event_name, tool_name, notification_type, message,
        tool_input: ((.tool_input // {}) | if type == "object"
          then {description, command, file_path, pattern, url} | with_entries(select(.value != null))
               | map_values(tostring | .[0:300])
          else {} end)}' 2>/dev/null |
  curl -s -m 2 -o /dev/null -X POST \
    -H "Content-Type: application/json" \
    -H "X-Flea-Hook-Token: $(cat "$token_file")" \
    --data-binary @- "http://127.0.0.1:${FLEA_PORT:-8737}/api/hook" 2>/dev/null
exit 0
