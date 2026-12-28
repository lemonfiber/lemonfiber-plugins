"""`bundle.py --self-test`: each rule of the dashboard's pictures, against the shape it
exists to refuse, with the sources answered from memory."""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import http.server
import pathlib
import struct
import tempfile
import threading
import urllib.error
from collections.abc import Iterator

import icons

Case = tuple[str, bool, bool]

COMMIT = "a" * 40


def png(wide: int = 64, high: int = 64, after: int = 8) -> bytes:
    return icons.HEADER + struct.pack(">II", wide, high) + b"\x00" * after


OURS, THEIRS = png(), png(high=32)


def index(**changed: object) -> str:
    said = {"commit": COMMIT, "origin": "https://github.com/x/y", "source": "x", "generic": "plain",
            "sha256": hashlib.sha256(THEIRS).hexdigest(), "file": "app.png", "schema": 1, "more": "",
            "drawn": "generic.png", "from": "generic.svg", "path": "png/app.png", "text": "licences/x.txt", **changed}
    return f"""schema = {said["schema"]}
[[generic]]
service = "{said["generic"]}"
why = "nobody drew it one"
[drawn]
file = "{said["drawn"]}"
from = "{said["from"]}"
sha256 = "{hashlib.sha256(OURS).hexdigest()}"
[[source]]
id = "x"
origin = "{said["origin"]}"
commit = "{said["commit"]}"
license = "MIT"
text = "{said["text"]}"
[[picture]]
file = "{said["file"]}"
source = "{said["source"]}"
path = "{said["path"]}"
sha256 = "{said["sha256"]}"
{said["more"]}"""


def plugin(name: str, **wiring: object) -> dict[str, dict]:
    return {name: {"service": [{"id": name, "port": 80}, {"id": f"{name}-adapter"}],
                   "wiring": [{"service": name, **wiring}]}}


def said(text: str | None = None, files: dict[str, bytes] | None = None, pinned: dict | None = None,
         link: str | None = None, fetch: icons.Fetch | None = None, waits: list[float] | None = None) -> str:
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
            return "\n".join(icons.copied_problems(root, fetch, (waits if waits is not None else []).append))
        return "\n".join(icons.problems(root, pinned or {}))


def unanswered(_url: str) -> bytes:
    raise OSError("nobody there")


def asked_of(*replies: bytes | OSError | int) -> tuple[str, int, list[float]]:
    """What is said of a picture whose source gives each of `replies` in turn, a number being
    the status it refuses with, how often it was asked, and each wait before it was asked again."""
    left, waits = list(replies), []

    def fetch(url: str) -> bytes:
        reply = left.pop(0)
        if isinstance(reply, int):
            raise urllib.error.HTTPError(url, reply, "no", http.client.HTTPMessage(), None)
        if isinstance(reply, OSError):
            raise reply
        return reply

    return said(fetch=fetch, waits=waits), len(replies) - len(left), waits


class Redirecting(http.server.BaseHTTPRequestHandler):
    """Sends whoever asks for `/asked` on to a picture elsewhere on this server."""

    def do_GET(self) -> None:
        self.send_response(302 if self.path == "/asked" else 200)
        self.send_header("Location", "/elsewhere")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_said: object) -> None:
        """Nothing: the self-test says what held."""


@contextlib.contextmanager
def redirecting() -> Iterator[str]:
    """Where a server of this test's own redirects from."""
    with http.server.HTTPServer(("127.0.0.1", 0), Redirecting) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/asked"
        finally:
            server.shutdown()


def followed() -> str:
    """What reading a redirected address says."""
    with redirecting() as asked:
        try:
            icons.fetched(asked)
        except OSError as refused:
            return str(refused)
    return ""


def cases() -> list[Case]:
    asked: list[str] = []
    spaced: list[str] = []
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
        ("a source off the forge refused", True, "<owner>/<name>, whole" in said(index(origin="https://else.example/x"))),
        ("an origin that is not one owner and one name refused", True,
         all("<owner>/<name>, whole" in said(index(origin=f"https://github.com/{at}")) for at in (
             "x", "x/", "x/y/", "x/y/z", "x/.", "x/..", "../y", "x/y?z", "x/y#z", "x/%79", "/x/y"))),
        ("a path an address would read as another refused", True,
         all("not one inside a repository" in said(index(path=at)) for at in (
             "../app.png", "png/../../app.png", "/app.png", "png//app.png", "./app.png", "app.png?x", "app.png#x",
             "png%2fapp.png", "png\\\\app.png", "app.png\\u0000"))),
        ("a licence's text that is not a file in licences/ refused", True,
         all("not a file in licences/" in said(index(text=at)) for at in (
             "../LICENSE", "licences/../x.txt", "x.txt", "app.png", "licences/a/x.txt", "icons.toml"))),
        ("a drawing that is not a file beside the picture refused", True,
         all("not a drawing beside it" in said(index(**{"from": at})) for at in (
             "../generic.svg", "a/generic.svg", "app.png", "icons.toml"))),
        ("a drawn picture that is not the generic one refused", True,
         "only generic.png is drawn here" in said(index(drawn="app.png"))),
        ("a copied picture named as the drawn one refused", True,
         "says it is copied" in said(index(file="generic.png"))),
        ("a copied picture whose file is no picture's name refused", True,
         "'../app.png' is not a picture's name" in said(index(file="../app.png"))),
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
        ("a held picture that is not its source's refused, whatever its digest in the index", True,
         "is not what x holds" in said(files={"app.png": OURS}, fetch=lambda _: THEIRS)),
        ("a path is written into an address as one", True,
         said(index(path="png/my app.png"), fetch=lambda url: spaced.append(url) or THEIRS) == ""
         and spaced == [f"https://raw.githubusercontent.com/x/y/{COMMIT}/png/my%20app.png"]),
        ("a source that does not answer refused", True, "nobody there" in said(fetch=unanswered)),
        ("a picture is asked for again where its source is too busy, broken or gone quiet", True,
         [asked_of(reply, THEIRS) for reply in (429, 503, OSError("nobody there"))] == [("", 2, [icons.WAITS_S[0]])] * 3),
        ("a picture still unread after every wait refused", True,
         asked_of(*[503] * 9) == ("app.png cannot be read at its source: HTTP Error 503: no", 4, [*icons.WAITS_S])),
        ("a picture its source says it does not have is not asked for again", True,
         asked_of(404, THEIRS)[1:] == (1, [])),
        ("a picture that is not its source's is not asked for again", True, asked_of(OURS, THEIRS)[1:] == (1, [])),
        ("a source that redirects refused, and the redirect not followed", True, "no redirect is followed" in followed()),
    ]
