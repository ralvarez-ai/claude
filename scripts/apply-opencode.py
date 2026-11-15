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
ENTRY = "~/.config/opencode/concise.md"


def load_config(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        sys.exit(f"{path}: not plain JSON ({error}); add the entry {ENTRY!r} by hand")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if the file or entry is missing")
    args = parser.parse_args()

    if not CONFIG_DIR.is_dir():
        print(f"{CONFIG_DIR}: no OpenCode config directory, skipped")
        return

    installed = CONFIG_DIR / "concise.md"
    config = CONFIG_DIR / "opencode.jsonc"

    if args.check:
        problems: list[str] = []
        if not installed.exists() or installed.read_bytes() != SOURCE.read_bytes():
            problems.append(str(installed))
        if not config.exists() or ENTRY not in load_config(config).get("instructions", []):
            problems.append(f"{config}: instructions entry {ENTRY!r}")
        if problems:
            print("missing:")
            for problem in problems:
                print(f"  - {problem}")
            sys.exit(1)
        print("OpenCode concise instructions: present")
        return

    shutil.copyfile(SOURCE, installed)
    print(f"installed: {installed}")

    data = load_config(config) if config.exists() else {"$schema": "https://opencode.ai/config.json"}
    entries = data.get("instructions", [])
    if ENTRY in entries:
        print(f"{config}: entry already present")
        return

    if config.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = CONFIG_DIR / f"opencode.jsonc.bak.{stamp}"
        shutil.copy2(config, backup)
        print(f"backup: {backup}")
    data["instructions"] = entries + [ENTRY]
    config.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"written: {config}")


if __name__ == "__main__":
    main()
