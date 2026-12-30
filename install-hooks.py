#!/usr/bin/env python3
"""Register (or remove) flea-hook.sh as Claude Code hooks in ~/.claude/settings.json.

    python3 install-hooks.py           add the hooks (safe to run twice)
    python3 install-hooks.py --remove  take them out again

Why hooks: a permission dialog ("allow this command?") is never written to the transcript, so
without them a flea waiting for your approval looks idle. Every hook is async, so Claude never
waits for it, and flea-hook.sh exits 0 even when the server is down.
Running sessions pick the change up on their own; a backup of the old file is left beside it.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

settingsFile = Path.home() / ".claude" / "settings.json"
hookScript = Path(__file__).resolve().with_name("flea-hook.sh")
# event -> matcher. PermissionRequest opens a wait; the rest close it or say the turn moved on.
hookedEvents = {
    "PermissionRequest": "*",
    "Notification": "permission_prompt",
    "PermissionDenied": "*",
    "PostToolUse": "*",
    "PostToolUseFailure": "*",
    "UserPromptSubmit": None,
    "Stop": None,
    "StopFailure": None,
    "SessionEnd": None,
}


def isFleaEntry(entry: dict) -> bool:
    return any(hookScript.name in str(hook.get("command", "")) for hook in entry.get("hooks", []))


def buildEntry(matcher: str | None) -> dict:
    entry: dict = {"hooks": [{"type": "command", "command": f"sh '{hookScript}'", "async": True, "timeout": 5}]}
    if matcher:
        entry = {"matcher": matcher, **entry}
    return entry


def main() -> None:
    isRemoving = "--remove" in sys.argv[1:]
    settings = json.loads(settingsFile.read_text()) if settingsFile.exists() else {}
    hooks = settings.setdefault("hooks", {})
    for eventName, matcher in hookedEvents.items():
        keptEntries = [entry for entry in hooks.get(eventName, []) if not isFleaEntry(entry)]
        if not isRemoving:
            keptEntries.append(buildEntry(matcher))
        if keptEntries:
            hooks[eventName] = keptEntries
        else:
            hooks.pop(eventName, None)
    if settingsFile.exists():
        shutil.copy2(settingsFile, settingsFile.with_name("settings.json.flea-backup"))
    settingsFile.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    print(f"{'Removed' if isRemoving else 'Installed'} flea hooks for {len(hookedEvents)} events in {settingsFile}")


if __name__ == "__main__":
    main()
