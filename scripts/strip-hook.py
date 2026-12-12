#!/usr/bin/env python3
"""Remove every hook whose command equals COMMAND from a Claude Code settings.json.

    strip-hook.py SETTINGS COMMAND

Backs the file up first when it changes; groups left empty are dropped, other hooks stay.
"""

import json
import shutil
import sys
import time
from pathlib import Path

EXPECTED_ARGC = 3
HOOKS_KEY = "hooks"
COMMAND_KEY = "command"
BACKUP_STAMP_FORMAT = "%Y%m%d-%H%M%S"
JSON_INDENT = 2
EXIT_OK = 0
EXIT_USAGE = 2


def main() -> int:
    if len(sys.argv) != EXPECTED_ARGC:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    path, command = Path(sys.argv[1]).expanduser(), sys.argv[2].strip()
    settings = json.loads(path.read_text())
    hooks, removed = settings.get(HOOKS_KEY, {}), 0
    for event in list(hooks):
        groups = []
        for group in hooks[event]:
            kept = [h for h in group.get(HOOKS_KEY, []) if h.get(COMMAND_KEY, "").strip() != command]
            removed += len(group.get(HOOKS_KEY, [])) - len(kept)
            if kept:
                groups.append({**group, HOOKS_KEY: kept})
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    if not removed:
        print(f"  = no '{command}' hook in {path}")
        return EXIT_OK
    stamp = time.strftime(BACKUP_STAMP_FORMAT)
    shutil.copy2(path, path.with_name(f"{path.name}.bak.{stamp}"))
    path.write_text(json.dumps(settings, indent=JSON_INDENT) + "\n")
    print(f"  ✓ removed {removed} '{command}' hook(s) from {path}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
