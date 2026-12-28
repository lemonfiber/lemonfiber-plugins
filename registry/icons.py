"""Hold the pictures the dashboard shows to what `bundle/icons/icons.toml` says of them (REPO-R121).

Every file in the directory is named there, and everything named there is a file: each
picture by its digest and the source, commit and path it was copied from, each source by
its licence and the text of it, and the one picture drawn here by what it was drawn from.
A picture is a PNG by its signature, from 16 to 1024 pixels wide and high by its header
and at most 128 KiB (ARCH-R994), and its name holds no dot but the one before `png`, so
the core can name a plugin's own picture as no picture here is named.

Every service of a pinned plugin the dashboard has an entry for has a picture, by the
name its wiring gives or its id, or is listed as showing the generic one, and why. A name a
manifest gives that no picture can have is read as none (ARCH-R313).

`copied_problems` reads each source at its commit and compares the file held here with it,
so a picture is what its source holds and not only what its digest here says. One the forge
gave no answer about, or answered that it was too busy or broken to, is asked for again
after each of `WAITS_S`, and refused only once it is still unread. The rest needs no network.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import struct
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable

import parts
import tree

INDEX = "icons.toml"
SCHEMA = 1
#: A picture's name: a service's id, or a name like one.
NAMED = re.compile(r"\A[a-z0-9]+(?:-[a-z0-9]+)*\.png\Z")
#: The one picture drawn here, which every service with none of its own shows.
GENERIC = "generic.png"
#: What it was drawn from, and where a licence's text lies: a file here and nowhere else.
DRAWING = re.compile(r"\A[a-z0-9]+(?:-[a-z0-9]+)*\.svg\Z")
TEXT = re.compile(r"\Alicences/[a-z0-9]+(?:-[a-z0-9]+)*\.txt\Z")
COMMIT = re.compile(r"\A[0-9a-f]{40}\Z")
#: A repository on the forge, whole: an owner and a name, neither of them a step up or none.
ORIGIN = re.compile(r"\A" + re.escape(parts.FORGE) + r"([A-Za-z0-9-]+)/((?!\.{1,2}\Z)[A-Za-z0-9._-]+)\Z")
#: What a path in a repository may not hold, since an address reads each as something else.
UNADDRESSED = re.compile(r"[?#%\\\x00-\x1f\x7f]")
SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: The signature, then the length and the type of the header every PNG opens with.
HEADER = SIGNATURE + b"\x00\x00\x00\x0dIHDR"
SIDES = range(16, 1025)
MOST_BYTES = 128 * 1024
#: Where a file of a repository on the forge is served as it is at a commit.
RAW = "https://raw.githubusercontent.com/"
TIMEOUT_S = 20
#: How long is waited before each further round of asking for what is still unread.
WAITS_S = (5, 20, 60)
#: The status saying too much was asked, and the first of those saying the forge failed.
TOO_MANY, FAILED = 429, 500
SOURCE_FIELDS = ("id", "origin", "commit", "license", "text")
PICTURE_FIELDS = ("file", "source", "path", "sha256")
DRAWN_FIELDS = ("file", "from", "sha256")
GENERIC_FIELDS = ("service", "why")

Fetch = Callable[[str], bytes]


def picture_problems(name: str, data: bytes) -> list[str]:
    """What keeps `data`, held as `name`, from being a picture the dashboard is given."""
    said = [] if NAMED.match(name) else [f"{name} is not lowercase words joined by dashes, then .png"]
    if len(data) > MOST_BYTES:
        said.append(f"{name} is larger than {MOST_BYTES // 1024} KiB")
    size = data[len(HEADER):len(HEADER) + 8]
    if not data.startswith(HEADER) or len(size) != 8:
        return [*said, f"{name} is not a PNG"]
    if any(side not in SIDES for side in struct.unpack(">II", size)):
        said.append(f"{name} is not from {SIDES.start} to {SIDES.stop - 1} pixels wide and high")
    return said


def rows(held: dict, name: str, fields: tuple[str, ...]) -> tuple[list[dict], list[str]]:
    """The tables called `name`, each holding `fields` as text and nothing else, and what is wrong."""
    found = parts.listed(held, name)
    good = [row for row in found if isinstance(row, dict) and set(row) == set(fields)
            and all(isinstance(value, str) and value for value in row.values())]
    return good, [f"a [[{name}]] does not name {', '.join(fields)} and nothing else"] * (len(found) - len(good))


def twice(names: Iterable[str]) -> list[str]:
    """Each of `names` given more than once."""
    seen: set[str] = set()
    return sorted({name for name in names if name in seen or seen.add(name)})


def drawn_problems(drawn: object) -> list[str]:
    """What is wrong with the row of the one picture drawn here."""
    if not isinstance(drawn, dict) or rows({"drawn": [drawn]}, "drawn", DRAWN_FIELDS)[1]:
        return [f"[drawn] does not name {', '.join(DRAWN_FIELDS)} and nothing else"]
    said = [] if drawn["file"] == GENERIC else [f"[drawn] names {drawn['file']!r}, and only {GENERIC} is drawn here"]
    if not DRAWING.match(drawn["from"]):
        said.append(f"[drawn] is from {drawn['from']!r}, which is not a drawing beside it")
    return said


def index_problems(held: dict) -> list[str]:
    """What is wrong with the index itself, before any file is read."""
    if held.get("schema") != SCHEMA:
        return [f"{INDEX} is not at schema {SCHEMA}"]
    sources, said = rows(held, "source", SOURCE_FIELDS)
    pictures, more = rows(held, "picture", PICTURE_FIELDS)
    generic, unsaid = rows(held, "generic", GENERIC_FIELDS)
    said += more + unsaid
    said += drawn_problems(held.get("drawn"))
    known = [row["id"] for row in sources]
    said += [f"{row['id']} is not at a full commit" for row in sources if not COMMIT.match(row["commit"])]
    said += [f"{row['id']}'s origin is not {parts.FORGE}<owner>/<name>, whole" for row in sources
             if not ORIGIN.match(row["origin"])]
    said += [f"{row['id']}'s text is not a file in licences/ here, {row['text']!r}" for row in sources
             if not TEXT.match(row["text"])]
    said += [f"{row['file']!r} is not a picture's name" for row in pictures if not NAMED.match(row["file"])]
    said += [f"{GENERIC} is drawn here, and a [[picture]] says it is copied" for row in pictures
             if row["file"] == GENERIC]
    said += [f"{row['file']}'s path is not one inside a repository, {row['path']!r}" for row in pictures
             if not tree.relative(row["path"]) or UNADDRESSED.search(row["path"])]
    said += [f"{row['file']} names a source {INDEX} does not have, {row['source']}" for row in pictures
             if row["source"] not in known]
    said += [f"the source {name} is named twice" for name in twice(known)]
    said += [f"{name} is named twice" for name in twice(row["file"] for row in pictures)]
    shows = [row["service"] for row in generic]
    said += [f"{name} is listed twice as showing the generic picture" for name in twice(shows)]
    files = {row["file"] for row in pictures}
    return said + [f"{name} is listed as showing the generic picture and has one of its own"
                   for name in shows if f"{name}.png" in files]


def file_problems(directory: pathlib.Path, held: dict) -> list[str]:
    """Every file against the index, and the index against every file."""
    found = {path.relative_to(directory).as_posix(): path for path in directory.rglob("*")
             if path.is_symlink() or not path.is_dir()}
    said = [f"{name} is a symbolic link" for name, path in sorted(found.items()) if path.is_symlink()]
    if said:
        return said
    digests = {row["file"]: row["sha256"] for row in (*held["picture"], held["drawn"])}
    named = {INDEX, held["drawn"]["from"], *digests, *(row["text"] for row in held["source"])}
    said = [f"{name} is held and {INDEX} does not name it" for name in sorted(found.keys() - named)]
    said += [f"{name} is named in {INDEX} and is not held" for name in sorted(named - found.keys())]
    for name in sorted(digests.keys() & found.keys()):
        data = found[name].read_bytes()
        said += picture_problems(name, data)
        if hashlib.sha256(data).hexdigest() != digests[name]:
            said.append(f"{name} is not the picture its digest in {INDEX} names")
    return said


def shown(manifest: dict) -> list[tuple[str, str]]:
    """Each service of `manifest` the dashboard has an entry for, and the picture it names."""
    services = [service for service in parts.services_of(manifest) if service.get("port") is not None]
    alone = parts.services_of(manifest)[0].get("id") if len(parts.services_of(manifest)) == 1 else None
    wired = {row.get("service", alone): row for row in parts.listed(manifest, "wiring") if isinstance(row, dict)}
    entries = []
    for service in services:
        name = str(service.get("id"))
        row = wired.get(name, {})
        asked = row.get("dashboard_icon")
        if row.get("dashboard_hidden") is not True:
            entries.append((name, asked if isinstance(asked, str) and NAMED.match(asked) else f"{name}.png"))
    return entries


def unpictured(held: dict, manifests: dict[str, dict]) -> list[str]:
    """Each pinned plugin's service with an entry, no picture and no line saying it has none."""
    files = {row["file"] for row in held["picture"]}
    generic = {row["service"] for row in parts.listed(held, "generic")}
    return [f"{plugin}'s service {service} has a dashboard entry, no picture {picture}, and is not listed in "
            f"{INDEX} as showing the generic one"
            for plugin, manifest in manifests.items() for service, picture in shown(manifest)
            if picture not in files and service not in generic]


def read(directory: pathlib.Path) -> tuple[dict | None, list[str]]:
    """The index of `directory`, or why it cannot be read."""
    try:
        held = tomllib.loads((directory / INDEX).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
        return None, [f"{INDEX} cannot be read: {unread}"]
    said = index_problems(held)
    return (None if said else held), said


def problems(directory: pathlib.Path, manifests: dict[str, dict]) -> list[str]:
    """Everything wrong with the pictures in `directory`, for the plugins pinned, with nothing fetched."""
    held, said = read(directory)
    if held is None:
        return said
    return file_problems(directory, held) + unpictured(held, manifests)


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Follows no redirect: the forge serves a file at a commit where it is asked for."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirected, and no redirect is followed", headers, fp)


def fetched(url: str) -> bytes:
    """What the forge serves at `url`, no more of it than one byte past the largest file held here."""
    with urllib.request.build_opener(NoRedirects).open(url, timeout=TIMEOUT_S) as reply:
        return reply.read(MOST_BYTES + 1)


def address(source: dict, path: str) -> str:
    """Where the forge serves `path` of `source`'s repository as it is at its commit."""
    return f"{RAW}{source['origin'].removeprefix(parts.FORGE)}/{source['commit']}/{urllib.parse.quote(path)}"


def passing(unread: OSError) -> bool:
    """Whether what kept a file from being read may be gone when it is asked for again."""
    return not isinstance(unread, urllib.error.HTTPError) or unread.code == TOO_MANY or unread.code >= FAILED


def answers(urls: list[str], fetch: Fetch, wait: Callable[[float], None]) -> dict[str, bytes | OSError]:
    """What each of `urls` holds, or what last kept it from being read."""
    found: dict[str, bytes | OSError] = {}
    asking = urls
    for waited in (0, *WAITS_S):
        if waited:
            wait(waited)
        for url in asking:
            try:
                found[url] = fetch(url)
            except OSError as unread:
                found[url] = unread
        asking = [url for url in asking if isinstance(found[url], OSError) and passing(found[url])]
        if not asking:
            break
    return found


def copied_problems(directory: pathlib.Path, fetch: Fetch = fetched,
                    wait: Callable[[float], None] = time.sleep) -> list[str]:
    """Each picture held here that is not, byte for byte, the file its source holds at its commit."""
    held, said = read(directory)
    if held is None:
        return said
    sources = {row["id"]: row for row in held["source"]}
    urls = {row["file"]: address(sources[row["source"]], row["path"]) for row in held["picture"]}
    found = answers(sorted(set(urls.values())), fetch, wait)
    for row in held["picture"]:
        ours = directory / row["file"]
        theirs = found[urls[row["file"]]]
        if isinstance(theirs, OSError):
            said.append(f"{row['file']} cannot be read at its source: {theirs}")
            continue
        if ours.is_symlink() or not ours.is_file() or ours.read_bytes() != theirs:
            said.append(f"{row['file']} is not what {row['source']} holds at {row['path']}")
    return said
