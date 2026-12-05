"""
Exile Advisor - updates.

Two parts, both only talking to this project's GitHub page:
  1. A once-a-day check of the project's GitHub Releases ("is there a newer version?").
  2. Updating, ONLY when you click "Update now": download that release's zip from GitHub,
     check it against the SHA-256 checksum published in the release notes, keep a copy of
     your current version, then unzip the new one over the program folder and restart.

Nothing is ever downloaded or installed without your click, and an update whose checksum
doesn't match (or that has no published checksum) is refused. Your gear, settings and themes
live in %APPDATA%\\ExileAdvisor and aren't touched. Nothing here interacts with the game.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.request
import zipfile

OWNER_REPO = "MrAnderson-101/exile-advisor"
RELEASES_API = f"https://api.github.com/repos/{OWNER_REPO}/releases?per_page=5"
RELEASES_PAGE = f"https://github.com/{OWNER_REPO}/releases"
ZIP_NAME = "ExileAdvisor.zip"
TOP = "exile_advisor/"                    # folder inside the release zip
ALLOWED_HOSTS = ("https://github.com/", "https://objects.githubusercontent.com/",
                 "https://api.github.com/", "https://release-assets.githubusercontent.com/")
_SHA_RE = re.compile(r"SHA-?256[^0-9a-fA-F]{0,40}([0-9a-fA-F]{64})")


def version_key(v: str) -> tuple:
    """'v1.8.0-beta' -> (1, 8, 0, 0); a full release sorts after its own beta: '1.8.0' -> (1, 8, 0, 1)."""
    v = (v or "").strip().lstrip("vV")
    core, _, pre = v.partition("-")
    nums = []
    for part in core.split(".")[:3]:
        try:
            nums.append(int(part))
        except ValueError:
            nums.append(0)
    nums += [0] * (3 - len(nums))
    return tuple(nums) + (0 if pre else 1,)


def parse_release(rel: dict) -> dict:
    """The parts of one GitHub release that matter here."""
    zip_url = ""
    for a in rel.get("assets") or []:
        if a.get("name") == ZIP_NAME:
            zip_url = a.get("browser_download_url") or ""
    m = _SHA_RE.search(rel.get("body") or "")
    return {"tag": rel.get("tag_name") or "", "url": rel.get("html_url") or RELEASES_PAGE,
            "zip": zip_url, "sha256": m.group(1).lower() if m else ""}


def latest_release(timeout: int = 10) -> dict:
    """Newest published (non-draft) release, or {} if none or offline. Sends nothing about you."""
    req = urllib.request.Request(RELEASES_API, headers={"User-Agent": "ExileAdvisor",
                                                        "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rels = json.loads(r.read().decode("utf-8"))
    for rel in rels:
        if not rel.get("draft") and rel.get("tag_name"):
            return parse_release(rel)
    return {}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: str, timeout: int = 60) -> str:
    if not url.startswith(ALLOWED_HOSTS):
        raise ValueError("refusing to download from outside GitHub")
    req = urllib.request.Request(url, headers={"User-Agent": "ExileAdvisor"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if not r.geturl().startswith(ALLOWED_HOSTS):        # redirects must stay on GitHub too
            raise ValueError("download was redirected outside GitHub")
        with open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    return dest


def check_zip(path: str) -> list:
    """Problems with a downloaded release zip ([] = fine): must be one exile_advisor/ folder holding the
    program, with no paths that could land outside it."""
    probs = []
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if TOP + "exile_advisor.py" not in names:
                probs.append("the zip doesn't contain exile_advisor/exile_advisor.py")
            for n in names:
                if not n.startswith(TOP) or ".." in n.replace("\\", "/").split("/") or n.startswith(("/", "\\")) \
                        or ":" in n:
                    probs.append(f"unexpected path in zip: {n[:80]}")
                    break
            bad = z.testzip()
            if bad:
                probs.append(f"damaged file in zip: {bad}")
    except zipfile.BadZipFile:
        probs.append("not a valid zip file")
    return probs


def backup_install(install_dir: str, backup_dir: str) -> str:
    """Copy the current program folder (not your data) so an update can be undone by hand."""
    if os.path.isdir(backup_dir):
        shutil.rmtree(backup_dir, ignore_errors=True)
    shutil.copytree(install_dir, backup_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
    return backup_dir


def apply_update(zip_path: str, install_dir: str) -> int:
    """Unzip the release's exile_advisor/ folder over install_dir. Returns how many files were written."""
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            rel = info.filename[len(TOP):]
            if not rel or info.is_dir():
                continue
            dest = os.path.normpath(os.path.join(install_dir, rel))
            if not dest.startswith(os.path.normpath(install_dir) + os.sep):
                raise ValueError(f"unsafe path: {info.filename}")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".new"
            with z.open(info) as src, open(tmp, "wb") as out:
                shutil.copyfileobj(src, out)
            os.replace(tmp, dest)
            n += 1
    return n


def update_to(rel: dict, install_dir: str, work_dir: str, progress=lambda msg: None) -> str:
    """The whole update. Returns '' when done, or a plain-English reason it was stopped (nothing changed)."""
    if not rel.get("zip"):
        return "this release has no ExileAdvisor.zip attached"
    if not re.fullmatch(r"[0-9a-f]{64}", rel.get("sha256", "")):
        return "this release doesn't list a SHA-256 checksum, so it can't be verified"
    os.makedirs(work_dir, exist_ok=True)
    zp = os.path.join(work_dir, ZIP_NAME)
    progress("Downloading…")
    download(rel["zip"], zp)
    progress("Checking the download…")
    got = sha256_file(zp)
    if got != rel["sha256"]:
        os.remove(zp)
        return "the download doesn't match the release's published checksum (deleted it)"
    probs = check_zip(zp)
    if probs:
        os.remove(zp)
        return probs[0]
    if not os.access(install_dir, os.W_OK):
        return "the program folder can't be written to (is it under Program Files?)"
    progress("Saving a copy of your current version…")
    backup_install(install_dir, os.path.join(work_dir, "previous-version"))   # undo by hand: copy it back
    progress("Installing…")
    backup = os.path.join(work_dir, "previous-version")
    try:
        apply_update(zp, install_dir)
    except Exception as e:                   # half-written update: put the old version back
        shutil.copytree(backup, install_dir, dirs_exist_ok=True)
        return f"installing failed ({e}); your previous version was put back"
    os.remove(zp)
    return ""
