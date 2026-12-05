"""
Build a release zip for GitHub and print what goes in the release notes.

Run from the repo folder:   python tools/make_release.py

It packs only the files Git tracks (so nothing personal or temporary slips in) into
dist/ExileAdvisor.zip, inside one exile_advisor/ folder, which is the layout the in-app
updater expects. Then it prints the SHA-256 checksum line to paste into the release notes.
The updater refuses a release without that line, so always include it.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP = "exile_advisor"


def tracked_files() -> list:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        return sorted(f for f in out.decode("utf-8").split("\0") if f)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("Couldn't list the repo's files with git. Run this from your exile-advisor repo folder, "
                 "after committing your changes.")


def main():
    with open(os.path.join(ROOT, "exile_advisor.py"), encoding="utf-8") as f:
        m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    version = m.group(1) if m else "?"
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        print("Note: you have uncommitted changes. Commit them first so the release matches the repo.\n")
    files = tracked_files()
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = os.path.join(ROOT, "dist", "ExileAdvisor.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            z.write(os.path.join(ROOT, rel), f"{TOP}/{rel}")
    h = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    print(f"Built {out}  ({len(files)} files, version {version})\n")
    print(f"Tag:   v{version}")
    print("Attach: dist/ExileAdvisor.zip  (keep that exact file name)\n")
    print("Paste this line into the release notes (the in-app updater needs it):\n")
    print(f"SHA-256: {h.hexdigest()}")


if __name__ == "__main__":
    main()
