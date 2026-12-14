#!/usr/bin/env python3
"""Install the concise instructions for OpenCode and register them in its config.

Copies instructions/concise.md to ~/.config/opencode/concise.md and adds the entry
"~/.config/opencode/concise.md" to the `instructions` array of
~/.config/opencode/opencode.jsonc. Entries already listed are kept, the entry is
never duplicated, and existing JSONC comments (`// *_START` marker blocks) are
preserved. Does nothing when OpenCode has no config directory, so it never
creates one.

Every write to the config is preceded by a timestamped backup. Re-running is
idempotent.

Usage:
    apply-opencode.py --check     exit 1 if the file or the entry is missing
    apply-opencode.py             apply
"""

from __future__ import annotations

import argparse
import json
import re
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


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments outside strings plus trailing commas."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    j += 1
            out.append(text[i : j + 1])
            i = j + 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            i = n if nl < 0 else nl
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(ch)
            i += 1
    cleaned = "".join(out)
    return re.sub(r",(\s*[}\]])", r"\1", cleaned)


def load_config(path: Path) -> dict:
    try:
        return json.loads(strip_jsonc(path.read_text(encoding=ENCODING)))
    except json.JSONDecodeError as error:
        sys.exit(f"{path}: invalid JSON/JSONC ({error}); add the entry {ENTRY!r} by hand")


def insert_entry_preserving_jsonc(raw: str, entry: str) -> str | None:
    """Insert entry into raw JSONC text without disturbing comments."""
    entry_json = json.dumps(entry)
    m = re.search(r'("instructions"\s*:\s*\[)(.*?)(\])', raw, re.S)
    if m:
        inner = m.group(2)
        if not inner.strip():
            replacement = f"{m.group(1)}\n    {entry_json}\n  {m.group(3)}"
        else:
            stripped = inner.rstrip()
            sep = "" if stripped.endswith(",") else ","
            replacement = f"{m.group(1)}{stripped}{sep}\n    {entry_json}\n  {m.group(3)}"
        return raw[: m.start()] + replacement + raw[m.end() :]

    brace = raw.rfind("}")
    if brace < 0:
        return None
    before = raw[:brace].rstrip()
    comma = "" if before.endswith("{") or before.endswith(",") else ","
    insertion = f'\n  "instructions": [\n    {entry_json}\n  ]\n'
    return before + comma + insertion + raw[brace:]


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

    if not config.exists():
        data = {"$schema": OPENCODE_SCHEMA_URL, INSTRUCTIONS_KEY: [ENTRY]}
        config.write_text(json.dumps(data, indent=JSON_INDENT, ensure_ascii=False) + "\n", encoding=ENCODING)
        print(f"written: {config}")
        return

    data = load_config(config)
    entries = data.get(INSTRUCTIONS_KEY, [])
    if ENTRY in entries:
        print(f"{config}: entry already present")
        return

    raw = config.read_text(encoding=ENCODING)
    updated = insert_entry_preserving_jsonc(raw, ENTRY)
    if updated is None:
        sys.exit(f"{config}: could not locate root object; add {ENTRY!r} by hand")

    stamp = datetime.now().strftime(BACKUP_STAMP_FORMAT)
    backup = CONFIG_DIR / f"{CONFIG_FILENAME}.bak.{stamp}"
    shutil.copy2(config, backup)
    print(f"backup: {backup}")
    config.write_text(updated, encoding=ENCODING)
    print(f"written: {config}")


if __name__ == "__main__":
    main()
