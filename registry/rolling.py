#!/usr/bin/env python3
"""The `main` each attempt of the train's bundle move builds on (OPS-R86).

A run's checkout is `main` as it was when the run started, and a bump that merged
since has moved `main` past it. A move built on the checkout would carry the copies
that merge replaced, so each attempt fetches `main` again, puts the tree at that
commit, removes what is untracked under `bundle/`, and builds there.

Run:  python3 registry/rolling.py --newest-main     prints the commit the tree is at
Exit 0 = the tree is at the newest `main`, 1 = it could not be put there.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

#: The branch every attempt builds on.
MAIN = "refs/heads/main"

#: The directory the move writes, cleaned of what no commit holds.
BUNDLE = "bundle"

#: A full commit, as `git rev-parse` prints one.
COMMIT = re.compile(r"[0-9a-f]{40}")


class Unfetched(Exception):
    """`main` could not be fetched, or the tree could not be put at it."""


def git(where: pathlib.Path, *args: str) -> str:
    """What `git` prints for `args` in `where`, or a refusal naming the command."""
    done = subprocess.run(["git", *args], cwd=where, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip() or f"exit {done.returncode}"
        raise Unfetched(f"git {' '.join(args)}: {said}")
    return done.stdout


def newest_main(where: pathlib.Path, remote: str = "origin") -> str:
    """Put the tree in `where` at `remote`'s `main` as it is now, and return that commit."""
    git(where, "fetch", "--quiet", "--no-tags", "--depth", "1", remote, MAIN)
    commit = git(where, "rev-parse", "FETCH_HEAD").strip()
    if COMMIT.fullmatch(commit) is None:
        raise Unfetched(f"{remote} answered {commit!r} for {MAIN}, which is not a full commit")
    git(where, "reset", "--quiet", "--hard", commit)
    git(where, "clean", "-fdq", "--", BUNDLE)
    return commit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--newest-main", action="store_true", required=True,
                        help="put the tree at origin's main as it is now and print that commit")
    parser.parse_args()
    try:
        print(newest_main(pathlib.Path.cwd()))
    except Unfetched as unfetched:
        print(f"::error::{unfetched}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
