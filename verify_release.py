#!/usr/bin/env python3
"""Check that every shipped source file belongs to this exact release."""
from pathlib import Path
import hashlib
import json
import sys

root = Path(__file__).resolve().parent
manifest = json.loads((root / "RELEASE_MANIFEST.json").read_text())
problems = []
for name, expected in manifest["sha256"].items():
    path = root / name
    if not path.is_file():
        problems.append("MISSING: " + name)
    elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        problems.append("MODIFIED: " + name)
if problems:
    print("\n".join(problems))
    print("Release check failed; extract the complete ZIP into a fresh directory.")
    sys.exit(1)
print(f"Release {manifest['release']}: all {len(manifest['sha256'])} source files verified.")
