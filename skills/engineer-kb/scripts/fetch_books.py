#!/usr/bin/env python3
"""fetch_books.py - download the open-licensed books into <skill>/library/.

Books whose licence allows redistribution are mirrored, unmodified, as assets of
this repository's GitHub release. The others are free to read but may not be
re-shared: the script prints their official pages so you can download them
yourself and save them at the path shown. Then run:  python3 scripts/kb.py build

  python3 scripts/fetch_books.py                 # everything that is mirrored
  python3 scripts/fetch_books.py --only up1,opamps
  python3 scripts/fetch_books.py --list          # show what would be fetched
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = "Nilove2018/engineer-kb-skill"
TAG = "books-v1"
SKILL_DIR = Path(__file__).resolve().parent.parent
_PLUGIN = "/.claude/plugins/" in SKILL_DIR.as_posix() + "/"
STATE = (Path(os.environ["KB_HOME"]).expanduser() if os.environ.get("KB_HOME")
         else Path.home() / ".claude" / "engineer-kb" if _PLUGIN else None)
BASE = f"https://github.com/{REPO}/releases/download/{TAG}/"


def asset_name(sid: str, meta: dict) -> str:
    return f"{sid}.zip" if meta.get("kind") == "ocw" else f"{sid}.pdf"


def download(url: str, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url) as r, tmp.open("wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / 1e6:6.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated source ids")
    ap.add_argument("--dest", default=str((STATE or SKILL_DIR) / "library"),
                    help="library folder (default: <skill>/library, or ~/.claude/engineer-kb/library for a plugin)")
    ap.add_argument("--list", action="store_true", help="only list what would be fetched")
    a = ap.parse_args()

    sources = json.loads((SKILL_DIR / "data" / "sources.json").read_text(encoding="utf-8"))["sources"]
    want = set(a.only.split(",")) if a.only else None
    lib = Path(a.dest).expanduser()
    manual = []
    for sid, meta in sources.items():
        if want and sid not in want:
            continue
        target = lib / meta["path"]
        if not meta.get("mirror"):
            manual.append((sid, meta))
            continue
        if target.exists():
            print(f"{sid:16} already present")
            continue
        url = BASE + asset_name(sid, meta)
        if a.list:
            print(f"{sid:16} {url}  ->  {target}")
            continue
        print(f"{sid:16} {meta['title']}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if meta.get("kind") == "ocw":
            z = target.parent / asset_name(sid, meta)
            download(url, z)
            with zipfile.ZipFile(z) as zf:
                zf.extractall(target.parent)
            z.unlink()
        else:
            download(url, target)

    if manual:
        print("\nNot redistributable - download these yourself (free) and save them at the path shown:")
        for sid, meta in manual:
            print(f"  {sid:16} {meta['title']}\n{'':19}from: {meta.get('home') or 'see BOOKS.md'}\n{'':19}save: {lib / meta['path']}")
    if not a.list:
        print("\nNext: python3 scripts/kb.py build")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
