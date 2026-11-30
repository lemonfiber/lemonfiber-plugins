"""Each attempt of the bundle move builds on `main` as the forge holds it then, not on
the run's checkout (`OPS-R86`); run by `bundle.py --self-test` through `test_bundle`."""

from __future__ import annotations

import pathlib
import tempfile

import rolling
from test_bundle import Case, refuses

#: Settings every commit made here is made with, whatever the machine's git says.
QUIET = ("-c", "user.name=train", "-c", "user.email=train@example.invalid", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=/dev/null")


def committed(where: pathlib.Path, files: dict[str, str]) -> str:
    """Write `files` in `where`, commit them, and return the commit."""
    for path, content in files.items():
        (where / path).parent.mkdir(parents=True, exist_ok=True)
        (where / path).write_text(content, encoding="utf-8")
    rolling.git(where, "add", "--all")
    rolling.git(where, *QUIET, "commit", "--quiet", "-m", "move")
    return rolling.git(where, "rev-parse", "HEAD").strip()


def cases() -> list[Case]:
    with tempfile.TemporaryDirectory() as box:
        forge = pathlib.Path(box) / "forge"
        run = pathlib.Path(box) / "run"
        forge.mkdir()
        rolling.git(forge, "init", "--quiet", "--initial-branch=main")
        committed(forge, {"bundle/bundle.toml": "audiobookshelf = 1\n", "registry/bundle.py": "one\n"})
        rolling.git(pathlib.Path(box), "clone", "--quiet", "--depth", "1", forge.as_uri(), str(run))

        merged = committed(forge, {"bundle/bundle.toml": "audiobookshelf = 2\n",
                                   "bundle/plugins/medusa/plugin.toml": "medusa\n"})
        (run / "bundle/bundle.toml").write_text("audiobookshelf = 1\nmedusa = 1\n", encoding="utf-8")
        (run / "bundle/plugins/stray").mkdir(parents=True)
        (run / "bundle/plugins/stray/plugin.toml").write_text("stray\n", encoding="utf-8")
        first = rolling.newest_main(run)
        found = [
            ("an attempt builds on the main merged after the run's checkout", True, first == merged),
            ("an attempt takes main's bundle over the checkout's", True,
             (run / "bundle/bundle.toml").read_text(encoding="utf-8") == "audiobookshelf = 2\n"),
            ("an attempt holds the copy main merged", True, (run / "bundle/plugins/medusa/plugin.toml").exists()),
            ("an attempt drops what an earlier attempt left untracked", False,
             (run / "bundle/plugins/stray").exists()),
            ("an attempt reports the commit its tree is at", True,
             rolling.git(run, "rev-parse", "HEAD").strip() == merged),
        ]

        later = committed(forge, {"registry/bundle.py": "two\n"})
        found += [
            ("the next attempt builds on main again", True, rolling.newest_main(run) == later),
            ("the next attempt runs main's own code", True,
             (run / "registry/bundle.py").read_text(encoding="utf-8") == "two\n"),
        ]

        rolling.git(forge, "branch", "--quiet", "--move", "main", "trunk")
        found.append(("a forge holding no main is refused", True,
                      refuses(lambda: rolling.newest_main(run), rolling.Unfetched)))
        return found
