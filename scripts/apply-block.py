#!/usr/bin/env python3
"""Keep one marked block of a source file inside a target instructions file.

    apply-block.py TARGET SOURCE NAME            write or replace the block
    apply-block.py TARGET SOURCE NAME --check    exit 1 if the block is missing or stale
    apply-block.py TARGET SOURCE NAME --remove   delete the block

The block sits between <!-- NAME_START --> and <!-- NAME_END -->, the same
convention CodeGraph uses, so other tools' blocks in the file are left alone.
"""

from enum import Enum
import re
import shutil
import sys
import time
from pathlib import Path

BACKUP_STAMP_FORMAT = "%Y%m%d-%H%M%S"
MARKER_START_TEMPLATE = "<!-- {name}_START -->"
MARKER_END_TEMPLATE = "<!-- {name}_END -->"
MIN_ARGS = 4
EXIT_OK = 0
EXIT_DIFF = 1
EXIT_USAGE = 2


class Mode(str, Enum):
    APPLY = "--apply"
    CHECK = "--check"
    REMOVE = "--remove"


def main() -> int:
    if len(sys.argv) < MIN_ARGS:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    target, source, name = Path(sys.argv[1]).expanduser(), Path(sys.argv[2]), sys.argv[3]
    raw_mode = sys.argv[4] if len(sys.argv) > MIN_ARGS else Mode.APPLY.value
    try:
        mode = Mode(raw_mode)
    except ValueError:
        print(f"unknown mode {raw_mode}", file=sys.stderr)
        return EXIT_USAGE

    start = MARKER_START_TEMPLATE.format(name=name)
    end = MARKER_END_TEMPLATE.format(name=name)
    block = f"{start}\n{source.read_text().strip()}\n{end}\n"
    current = target.read_text() if target.exists() else ""
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n?", re.S)

    if mode is Mode.CHECK:
        return EXIT_OK if block in current else EXIT_DIFF

    if mode is Mode.REMOVE:
        updated = pattern.sub("", current)
    else:
        updated = pattern.sub(lambda _: block, current, count=1) if pattern.search(current) \
            else (current.rstrip("\n") + "\n\n" if current.strip() else "") + block

    if updated == current:
        print(f"  = {name} block unchanged in {target}")
        return EXIT_OK
    if target.exists():
        stamp = time.strftime(BACKUP_STAMP_FORMAT)
        shutil.copy2(target, target.with_name(f"{target.name}.bak.{stamp}"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(updated)
    action = "removed from" if mode is Mode.REMOVE else "written to"
    print(f"  ✓ {name} block {action} {target}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
