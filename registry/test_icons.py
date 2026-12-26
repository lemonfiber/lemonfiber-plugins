"""`bundle.py --self-test`: each rule of the dashboard's pictures, against the shape it
exists to refuse, with the sources answered from memory."""

from __future__ import annotations

import hashlib
import pathlib
import struct
import tempfile

import icons

Case = tuple[str, bool, bool]

COMMIT = "a" * 40


def png(wide: int = 64, high: int = 64, after: int = 8) -> bytes:
    return icons.HEADER + struct.pack(">II", wide, high) + b"\x00" * after


OURS, THEIRS = png(), png(high=32)


def index(**changed: object) -> str:
    said = {"commit": COMMIT, "origin": "https://github.com/x/y", "source": "x", "generic": "plain",
            "sha256": hashlib.sha256(THEIRS).hexdigest(), "file": "app.png", "schema": 1, "more": "", **changed}
    return f"""schema = {said["schema"]}
[[generic]]
service = "{said["generic"]}"
why = "nobody drew it one"
[drawn]
file = "generic.png"
from = "generic.svg"
sha256 = "{hashlib.sha256(OURS).hexdigest()}"
[[source]]
id = "x"
origin = "{said["origin"]}"
commit = "{said["commit"]}"
license = "MIT"
text = "licences/x.txt"
[[picture]]
file = "{said["file"]}"
source = "{said["source"]}"
path = "png/app.png"
sha256 = "{said["sha256"]}"
{said["more"]}"""


def plugin(name: str, **wiring: object) -> dict[str, dict]:
    return {name: {"service": [{"id": name, "port": 80}, {"id": f"{name}-adapter"}],
                   "wiring": [{"service": name, **wiring}]}}


def said(text: str | None = None, files: dict[str, bytes] | None = None, pinned: dict | None = None,
         link: str | None = None, fetch: icons.Fetch | None = None) -> str:
    """What is said of a directory of pictures that holds, but for what is given."""
    laid = {"generic.png": OURS, "generic.svg": b"<svg/>", "licences/x.txt": b"MIT", "app.png": THEIRS,
            "icons.toml": (index() if text is None else text).encode(), **(files or {})}
    with tempfile.TemporaryDirectory() as made:
        root = pathlib.Path(made)
        for name, data in laid.items():
            (root / name).parent.mkdir(exist_ok=True)
            (root / name).write_bytes(data)
        if link:
            (root / link).unlink(missing_ok=True)
            (root / link).symlink_to(root / "generic.png")
        if fetch:
            return "\n".join(icons.copied_problems(root, fetch))
        return "\n".join(icons.problems(root, pinned or {}))


def unanswered(_url: str) -> bytes:
    raise OSError("nobody there")


def cases() -> list[Case]:
    asked: list[str] = []
    twice = index(more='[[picture]]\nfile = "app.png"\nsource = "x"\npath = "p"\nsha256 = "0"\n')
    return [
        ("pictures that are what their index says hold", True, said(pinned=plugin("app")) == ""),
        ("a picture the index does not name refused", True, "does not name it" in said(files={"new.png": OURS})),
        ("a picture named and not held refused", True, "gone.png is named" in said(index(file="gone.png"))),
        ("a picture whose digest differs refused", True, "its digest" in said(files={"app.png": OURS})),
        ("a picture that is not a PNG by its bytes refused", True,
         "app.png is not a PNG" in said(files={"app.png": b"<svg/>"})),
        ("a PNG cut off inside its header refused", True,
         "app.png is not a PNG" in said(files={"app.png": THEIRS[:20]})),
        ("a picture under 16 or over 1024 pixels a side refused, and one at either held", True,
         [bool(icons.picture_problems("a.png", png(wide, high)))
          for wide, high in ((15, 64), (64, 15), (1025, 64), (64, 1025), (16, 1024))]
         == [True, True, True, True, False]),
        ("a picture over 128 KiB refused, and one of 128 KiB held", True,
         [bool(icons.picture_problems("a.png", png(after=icons.MOST_BYTES - 24 + more))) for more in (0, 1)]
         == [False, True]),
        ("a picture's name with a dot in it, a capital or a path refused", True,
         all(icons.picture_problems(name, OURS) for name in ("a.own.png", "App.png", "a/b.png", "a.svg", ".png"))),
        ("a symbolic link among the pictures refused", True, "app.png is a symbolic link" in said(link="app.png")),
        ("an index at another schema refused", True, "not at schema 1" in said(index(schema=2))),
        ("an index that is not TOML refused", True, "cannot be read" in said("schema =")),
        ("a source at no full commit refused", True, "full commit" in said(index(commit="main"))),
        ("a source off the forge refused", True, "not a repository" in said(index(origin="https://else.example/x"))),
        ("a picture of no named source refused", True, "does not have, z" in said(index(source="z"))),
        ("a picture named twice refused", True, "app.png is named twice" in said(twice)),
        ("a picture missing a field refused", True,
         "a [[picture]] does not name" in said(index(more='[[picture]]\nfile = "b.png"\n'))),
        ("a service listed as generic that has a picture refused", True,
         "has one of its own" in said(index(generic="app"))),
        ("a service listed as generic without a reason refused", True,
         "a [[generic]] does not name service, why" in said(index(more='[[generic]]\nservice = "b"\n'))),
        ("a service listed as generic twice refused", True,
         "plain is listed twice" in said(index(more='[[generic]]\nservice = "plain"\nwhy = "x"\n'))),
        ("a pinned service with an entry and no picture refused", True,
         "other's service other" in said(pinned=plugin("other"))),
        ("a pinned service listed as generic holds", True, said(pinned=plugin("plain")) == ""),
        ("a pinned service with no entry needs no picture", True,
         said(pinned=plugin("other", dashboard_hidden=True)) == ""),
        ("a pinned service showing another held picture holds", True,
         said(pinned=plugin("other", dashboard_icon="app.png")) == ""),
        ("a name no picture can have is read as none", True,
         "no picture other.png" in said(pinned=plugin("other", dashboard_icon="mdi-magnet"))),
        ("a wiring naming no service is about the only one", True,
         said(pinned={"o": {"service": [{"id": "o", "port": 1}], "wiring": [{"dashboard_icon": "app.png"}]}}) == ""),
        ("a picture is read from its source at its commit", True,
         said(fetch=lambda url: asked.append(url) or THEIRS) == ""
         and asked == [f"https://raw.githubusercontent.com/x/y/{COMMIT}/png/app.png"]),
        ("a picture its source does not hold refused", True, "is not what x holds" in said(fetch=lambda _: OURS)),
        ("a source that does not answer refused", True, "nobody there" in said(fetch=unanswered)),
    ]
