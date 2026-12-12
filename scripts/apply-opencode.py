#!/usr/bin/env python3
"""Install the concise instructions for OpenCode and register them in its config.

Copies instructions/concise.md to ~/.config/opencode/concise.md and adds the entry
"~/.config/opencode/concise.md" to the `instructions` array of
~/.config/opencode/opencode.jsonc. Entries already listed are kept, and the entry
is never duplicated. Does nothing when OpenCode has no config directory, so it
never creates one. The config must be plain JSON: a file with comments is
reported, not rewritten.

Every write to the config is preceded by a timestamped backup. Re-running is
idempotent.

Usage:
    apply-opencode.py --check     exit 1 if the file or the entry is missing
    apply-opencode.py             apply
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "instructions" / "concise.md"
CONFIG_DIR = Path.home() / ".config" / "opencode"
CONCISE_FILENAME = "concise.md"
CONFIG_FILENAME = "opencode.jsonc"
ENTRY = f"~/.config/opencode/{CONCISE_FILENAME}"
OPENCODE_SCHEMA_URL = "https://opencode.ai/config.json"
INSTRUCTIONS_KEY = "instructions"
BACKUP_STAMP_FORMAT = "%Y%m%d-%H%M%S"
JSON_INDENT = 2
ENCODING = "utf-8"


def load_config(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding=ENCODING))
    except json.JSONDecodeError as error:
        sys.exit(f"{path}: not plain JSON ({error}); add the entry {ENTRY!r} by hand")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if the file or entry is missing")
    args = parser.parse_args()

    if not CONFIG_DIR.is_dir():
        print(f"{CONFIG_DIR}: no OpenCode config directory, skipped")
        return

    installed = CONFIG_DIR / CONCISE_FILENAME
    config = CONFIG_DIR / CONFIG_FILENAME

    if args.check:
        problems: list[str] = []
        if not installed.exists() or installed.read_bytes() != SOURCE.read_bytes():
            problems.append(str(installed))
        if not config.exists() or ENTRY not in load_config(config).get(INSTRUCTIONS_KEY, []):
            problems.append(f"{config}: {INSTRUCTIONS_KEY} entry {ENTRY!r}")
        if problems:
            print("missing:")
            for problem in problems:
                print(f"  - {problem}")
            sys.exit(1)
        print("OpenCode concise instructions: present")
        return

    shutil.copyfile(SOURCE, installed)
    print(f"installed: {installed}")

    data = load_config(config) if config.exists() else {"$schema": OPENCODE_SCHEMA_URL}
    entries = data.get(INSTRUCTIONS_KEY, [])
    if ENTRY in entries:
        print(f"{config}: entry already present")
        return

    if config.exists():
        stamp = datetime.now().strftime(BACKUP_STAMP_FORMAT)
        backup = CONFIG_DIR / f"{CONFIG_FILENAME}.bak.{stamp}"
        shutil.copy2(config, backup)
        print(f"backup: {backup}")
    data[INSTRUCTIONS_KEY] = entries + [ENTRY]
    config.write_text(json.dumps(data, indent=JSON_INDENT, ensure_ascii=False) + "\n", encoding=ENCODING)
    print(f"written: {config}")


if __name__ == "__main__":
    main()
