"""`bundle.py --self-test`: each rule of the bundle and its copies, against the shape it
exists to refuse, at both schemas, and the tree digest against its vector."""

from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import tempfile

import check
import entry as entries_module
import index
import keyed
import parts
import tree

import bundle

Case = tuple[str, bool, bool]

EMPTY = """# commentary

schema = 1

plugin = []
"""

PIN = {
    "id": "jellyfin",
    "origin": "https://github.com/lemonfiber/plugin-jellyfin",
    "release": "0.18.0",
    "revision": "0123456789abcdef0123456789abcdef01234567",
    "manifest": index.DIGEST + "0" * 64,
    "fills": ["media.serve"],
}

OTHER = {**PIN, "id": "komga", "origin": "https://github.com/lemonfiber/plugin-komga"}

COPY = b"""schema_version = 1

[plugin]
id = "jellyfin"

[[service]]
id = "jellyfin"
tag = "10.10.7"
provides = ["media.serve"]

[[service]]
id = "adapter"
tag = "0.18.0"
speaks = ["media.serve@1", "identity.source@1"]
fronts = "jellyfin"
"""

OPENING = "schema = 1\n\n"

A_COMMIT = "5e3ef10f7037f6a53d5bfd2cf87ed1c69cbc4387"

#: The identity every image lemonfiber builds is read as signed by in the self-test, which
#: fetches no tree.
SUBJECT = f"{keyed.SPEC_WORKFLOWS}adapter-release.yml@{A_COMMIT}"


def bundle_of(*pins: dict) -> str:
    return OPENING + bundle.rendered(list(pins))


def refuses(call, *refusals: type[Exception]) -> bool:
    """Whether `call` refuses, with one of `refusals` or a bundle `Refusal`."""
    try:
        call()
    except (bundle.Refusal, *refusals):
        return True
    return False


def shapes() -> list[Case]:
    """`read` at schema 1, against each shape of bundle it exists to refuse."""
    good = bundle_of(PIN)
    refused = [
        ("a schema this does not read refused", good.replace("schema = 1", "schema = 3")),
        ("a schema that is true refused", good.replace("schema = 1", "schema = true")),
        ("a bundle naming no list refused", "schema = 1\n"),
        ("a key a bundle does not say refused", "forms = []\n" + good),
        ("a stack table at schema 1 refused", 'profile = []\n' + good),
        ("a pin missing a field refused", good.replace('fills    = ["media.serve"]\n', "")),
        ("a field a pin does not say refused", good + 'note     = "no"\n'),
        ("an id that is not one refused", good.replace('"jellyfin"', '"Jellyfin"')),
        ("an ssh origin refused", good.replace("https://github.com/", "ssh://git@github.com/")),
        ("a branch where a revision belongs refused", good.replace(f'"{PIN["revision"]}"', '"main"')),
        ("a release carrying its v refused", good.replace('"0.18.0"', '"v0.18.0"')),
        ("a pre-release refused", good.replace('"0.18.0"', '"0.18.0-rc.1"')),
        ("a release with a leading zero refused", good.replace('"0.18.0"', '"0.018.0"')),
        ("a release of two numbers refused", good.replace('"0.18.0"', '"0.18"')),
        ("a digest without its algorithm refused", good.replace(index.DIGEST, "")),
        ("fills that is not a list refused", good.replace('["media.serve"]', '"media.serve"')),
        ("a capability filled twice refused", good.replace('["media.serve"]', '["media.serve", "media.serve"]')),
        ("one plugin pinned twice refused", OPENING + bundle.rendered([PIN]) + "\n" + bundle.rendered([PIN])),
        ("one origin pinned under two ids refused", bundle_of(PIN, {**OTHER, "origin": PIN["origin"]})),
        ("pins out of id order refused", OPENING + bundle.rendered([OTHER]) + "\n" + bundle.rendered([PIN])),
        ("a pin written another way refused", good.replace("id       =", "id =")),
    ]
    named_both = ""
    try:
        bundle.read(good.replace("schema = 1", "schema = 3"))
    except bundle.Refusal as refusal:
        named_both = str(refusal)
    return [
        ("an empty bundle is read", False, refuses(lambda: bundle.read(EMPTY))),
        ("a bundle of two pins is read", False, refuses(lambda: bundle.read(bundle_of(PIN, OTHER)))),
        ("the bundle writes back what it reads", True, OPENING + bundle.rendered(bundle.read(good).pins) == good),
        ("a refused schema names both it reads", True, "1 and 2" in named_both),
        *((what, True, refuses(lambda text=text: bundle.read(text))) for what, text in refused),
    ]


def pairs() -> list[Case]:
    """`copies` and `paired` over a directory of schema 1 copies."""
    with tempfile.TemporaryDirectory() as box:
        directory = pathlib.Path(box)
        (directory / tree.PLACEHOLDER).touch()
        (directory / "jellyfin.toml").write_bytes(COPY)
        found = bundle.copies(directory)
        said = [
            ("the placeholder is not a copy", True, set(found) == {"jellyfin"}),
            ("a pin and its copy pair", True, not bundle.paired([PIN], found)),
            ("a copy no pin names refused", True, bool(bundle.paired([], found))),
            ("a pin with no copy refused", True, bool(bundle.paired([PIN, OTHER], found))),
        ]
        pinned = {**PIN, "manifest": index.digest(COPY)}
        with contextlib.redirect_stdout(io.StringIO()):
            said += [
                ("copies that are the bytes their pins name hold offline", True,
                 bundle.offline_holds(bundle.Bundle(1, [pinned]), found) == 0),
                ("a copy that is not the bytes its pin names refused offline", True,
                 bundle.offline_holds(bundle.Bundle(1, [PIN]), found) == 1),
            ]
        (directory / "notes.md").write_text("no", encoding="utf-8")
        said.append(("a file that is not a copy refused", True, refuses(lambda: bundle.copies(directory))))
        (directory / "notes.md").unlink()
        said.append(("a directory is not a copy at schema 1", True, refuses(
            lambda: (directory / "komga").mkdir() or bundle.copies(directory))))
        return said


def held_copies() -> list[Case]:
    """`held_to_pin`, against each way a schema 1 copy can fail to say what its pin says."""
    pinned = {**PIN, "manifest": index.digest(COPY)}
    changed = [
        ("an adapter tagged at another release refused", COPY.replace(b'"0.18.0"', b'"0.17.0"')),
        ("a copy with no adapter service refused",
         COPY.replace(b'speaks = ["media.serve@1", "identity.source@1"]\n', b"")),
        ("a copy declaring another id refused",
         COPY.replace(b'id = "jellyfin"\n\n[[service]]', b'id = "emby"\n\n[[service]]', 1)),
        ("a copy that is not TOML refused", COPY + b"[["),
    ]
    return [
        ("a copy that says what its pin says holds", True, not bundle.held_to_pin(pinned, COPY)),
        ("a copy whose digest is not its pin's refused", True, bool(bundle.held_to_pin(PIN, COPY))),
        *((what, True, bool(bundle.held_to_pin({**PIN, "manifest": index.digest(text)}, text)))
          for what, text in changed),
        ("a capability spoken by the adapter may be filled", True,
         not bundle.held_to_pin({**pinned, "fills": ["identity.source"]}, COPY)),
        ("a capability the copy neither provides nor speaks refused", True,
         bool(bundle.held_to_pin({**pinned, "fills": ["request.intake"]}, COPY))),
    ]


def moves() -> list[Case]:
    """`released`, `moved` and `wanted` at schema 1: what a move takes, keeps and carries."""
    to = bundle.moved(PIN, "f" * 40, COPY)
    rolling = [{**PIN, "revision": "a" * 40}, {**OTHER, "revision": "b" * 40}]
    unreleased = [
        ("a manifest with no adapter has no release", COPY.replace(b"speaks", b"listens")),
        ("adapters at two releases have no release",
         COPY + b'\n[[service]]\nid = "second"\ntag = "0.17.0"\nspeaks = ["media.serve@1"]\n'),
        ("an adapter tagged with its v has no release", COPY.replace(b'"0.18.0"', b'"v0.18.0"')),
        ("an adapter tagged at a pre-release has no release", COPY.replace(b'"0.18.0"', b'"0.18.0-rc.1"')),
    ]
    return [
        ("the release is the adapter's tag", True, bundle.released(COPY) == "0.18.0"),
        *((what, True, refuses(lambda text=text: bundle.released(text))) for what, text in unreleased),
        ("a move takes the revision, the release and the digest", True,
         (to["revision"], to["release"], to["manifest"]) == ("f" * 40, "0.18.0", index.digest(COPY))),
        ("a move keeps what a person chose", True, (to["origin"], to["fills"]) == (PIN["origin"], PIN["fills"])),
        ("a move to a branch refused", True,
         refuses(lambda: bundle.moved(PIN, "main", COPY), entries_module.Refusal)),
        ("a move to a manifest that cannot fill the pin refused", True,
         refuses(lambda: bundle.moved({**PIN, "fills": ["request.intake"]}, "f" * 40, COPY))),
        ("the rolling branch's other moves are carried, the one asked last", True,
         bundle.wanted(("komga", "c" * 40), rolling, [PIN, OTHER]) == [("jellyfin", "a" * 40), ("komga", "c" * 40)]),
        ("a pin the rolling branch holds where main does is not moved again", True,
         bundle.wanted(("komga", "c" * 40), [PIN], [PIN, OTHER]) == [("komga", "c" * 40)]),
        ("a pin main no longer holds is not carried", True,
         bundle.wanted(("jellyfin", "c" * 40), rolling, [PIN]) == [("jellyfin", "c" * 40)]),
    ]


def ancestry() -> tuple[str | None, str | None]:
    """`on_main` against a repository whose default branch holds one commit and whose
    other branch holds another, the way a fork's commit is served through its parent."""
    with tempfile.TemporaryDirectory() as box:
        origin = pathlib.Path(box)
        git = ("git", "-c", "user.name=self-test", "-c", "user.email=self-test@invalid",
               "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null")
        check.ran("git", "init", "--quiet", "--initial-branch=main", at=origin)
        check.ran(*git, "commit", "--quiet", "--allow-empty", "-m", "main", at=origin)
        held = check.ran("git", "rev-parse", "HEAD", at=origin).stdout.strip()
        check.ran("git", "checkout", "--quiet", "-b", "fork", at=origin)
        check.ran(*git, "commit", "--quiet", "--allow-empty", "-m", "fork", at=origin)
        forked = check.ran("git", "rev-parse", "HEAD", at=origin).stdout.strip()
        check.ran("git", "checkout", "--quiet", "main", at=origin)
        return bundle.on_main(str(origin), held), bundle.on_main(str(origin), forked)


def bindings() -> list[Case]:
    """`bound`, `applied` and `on_main`: who may move a pin, and to what."""
    good = bundle_of(PIN)
    with tempfile.TemporaryDirectory() as box:
        directory = pathlib.Path(box)
        (directory / bundle.BUNDLE_FILE).write_text(good, encoding="utf-8")
        elsewhere = refuses(lambda: bundle.applied(("jellyfin", "f" * 40), OTHER["origin"], None,
                                                   directory / bundle.BUNDLE_FILE, directory))
        untouched = (directory / bundle.BUNDLE_FILE).read_text(encoding="utf-8") == good
    on, off = ancestry()
    return [
        ("a move asked for by another repository refused, the bundle untouched", True, elsewhere and untouched),
        ("a move asked for by the pinned repository is bound to it", False,
         refuses(lambda: bundle.bound([PIN], "jellyfin", PIN["origin"] + ".git"))),
        ("a move of a plugin the bundle does not pin refused", True,
         refuses(lambda: bundle.bound([PIN], "komga", OTHER["origin"]))),
        ("a revision on the origin's default branch is on it", True, on is None),
        ("a revision only on another branch refused", True, off is not None),
    ]


def vector() -> list[Case]:
    """The tree digest, against the vector any reader of it can be held to (ARCH-R267)."""
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        for path, content in tree.VECTOR_FILES.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(content)
        files = tree.read(root, tree.manifest_of(root))
        (root / "config" / "example" / "linked").symlink_to(root / "README.md")
        linked = refuses(lambda: tree.read(root, tree.manifest_of(root)), tree.Unreadable)
        (root / "config" / "example" / "linked").unlink()
        (root / "recordings" / "example" / "catalogue.json").unlink()
        unrecorded = refuses(lambda: tree.read(root, tree.manifest_of(root)), tree.Unreadable)
    return [
        ("the tree is the manifest, starting files, named recordings and conformance", True,
         [path for path, _ in files] == tree.VECTOR_PATHS),
        ("the listing is sha256sum's, sorted bytewise", True, tree.listing(files) == tree.VECTOR_LISTING),
        ("the digest is the vector's", True, tree.digest(files) == tree.VECTOR_DIGEST),
        ("a symbolic link in a tree refused", True, linked),
        ("a recording the manifest names and the tree lacks refused", True, unrecorded),
        ("a recording outside the repository refused", True, not tree.relative("../fixtures/a.json")),
        ("too many starting files refused", True, refuses(lambda: crowded(tree.MOST_STARTING_FILES + 1, 1),
                                                          tree.Unreadable)),
        ("starting files too heavy refused", True, refuses(lambda: crowded(1, tree.MOST_STARTING_BYTES + 1),
                                                           tree.Unreadable)),
        ("starting files at the bounds are read", False, refuses(lambda: crowded(tree.MOST_STARTING_FILES, 1),
                                                                 tree.Unreadable)),
    ]


def crowded(count: int, size: int) -> list:
    """A tree whose one service starts with `count` files of `size` bytes."""
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        (root / "config" / "one").mkdir(parents=True)
        (root / tree.MANIFEST).write_bytes(b"")
        for number in range(count):
            (root / "config" / "one" / f"{number}.conf").write_bytes(b"x" * size)
        return tree.read(root, {"service": [{"id": "one"}]})


def escapes() -> list[Case]:
    """A path out of the tree, written with `..`, written absolute or reached through a symbolic
    link, refused wherever a tree is read."""
    with tempfile.TemporaryDirectory() as box:
        outside = pathlib.Path(box) / "outside.json"
        outside.write_bytes(b"{}\n")
        root = pathlib.Path(box) / "tree"
        (root / "recordings").mkdir(parents=True)
        (root / "config").mkdir()
        (root / tree.MANIFEST).write_bytes(b"")
        (root / "recordings" / "linked.json").symlink_to(outside)
        (root / "config" / "out").symlink_to(box)
        (root / parts.DOCKERFILE).symlink_to(outside)
        linked = pathlib.Path(box) / "linked"
        linked.mkdir()
        (linked / tree.MANIFEST).symlink_to(outside)

        def contains(path: str) -> bool:
            return not refuses(lambda: tree.contained(root, path), tree.Unreadable)

        def recorded(path: str) -> bool:
            return refuses(lambda: tree.read(root, {"claim": [{"fixture": path}]}), tree.Unreadable)

        def started(service: str) -> bool:
            return refuses(lambda: tree.read(root, {"service": [{"id": service}]}), tree.Unreadable)

        return [
            ("a path written with .. is not contained", False, contains("../outside.json")),
            ("an absolute path is not contained", False, contains(str(outside))),
            ("a path linked out of the tree is not contained", False, contains("recordings/linked.json")),
            ("a directory linked out of the tree is not contained", False, contains("config/out/outside.json")),
            ("a path inside the tree is contained", True, contains(tree.MANIFEST)),
            ("the tree itself is contained", True, contains(tree.TOP)),
            ("a recording written with .. refused", True, recorded("../outside.json")),
            ("a recording written absolute refused", True, recorded(str(outside))),
            ("a recording linked out of the tree refused", True, recorded("recordings/linked.json")),
            ("a service id written with .. refused", True, started("..")),
            ("starting files linked out of the tree refused", True, started("out")),
            ("a manifest linked out of the tree refused", True,
             refuses(lambda: tree.manifest_of(linked), tree.Unreadable)),
            ("a Dockerfile linked out of the tree refused", True,
             parts.unshipped_problems("one", {}, root) == [f"{parts.DOCKERFILE} is outside the tree"]),
        ]


SAB = b"""schema_version = 1

[plugin]
id = "sabnzbd"
upstream = "https://github.com/sabnzbd/sabnzbd"
license = "GPL-2.0-only"
forms = ["dl", "full"]

[[service]]
id = "sabnzbd"
image = "docker.io/linuxserver/sabnzbd"
tag = "4.5.3"
port = 8080
bind = "loopback"
criticality = "enhancing"
reaches = "The Usenet servers you name"
asks_for = "The articles a download needs"
provides = ["download.usenet"]

[[claim]]
capability = "download.usenet"

[[claim.probe]]
id = "queue"
fixture = "recordings/sabnzbd/queue.json"
"""

JELLY = b"""schema_version = 1

[plugin]
id = "jellyfin"
upstream = "https://github.com/jellyfin/jellyfin"
license = "GPL-2.0-only"
forms = ["full"]

[[service]]
id = "jellyfin"
image = "docker.io/jellyfin/jellyfin"
tag = "10.10.7"
port = 8096
bind = "lan"
criticality = "essential"
reaches = ""
asks_for = "Nothing"
provides = ["media.serve"]
replaces = "jellyfin"

[[service]]
id = "jellyfin-adapter"
image = "ghcr.io/lemonfiber/plugin-jellyfin"
tag = "0.18.0"
reaches = ""
asks_for = "Nothing"
speaks = ["media.serve@1", "identity.source@1"]
fronts = "jellyfin"

[[ask]]
service = "jellyfin"
capability = "download.usenet"
"""

CADDY = b"""schema_version = 1

[plugin]
id = "caddy"
upstream = "https://github.com/caddyserver/caddy"
license = "Apache-2.0"
forms = ["full"]

[[service]]
id = "caddy"
image = "docker.io/library/caddy"
tag = "2.11.6"
port = 80
bind = "lan"
criticality = "optional"
reaches = ""
asks_for = "Nothing"
provides = ["proxy.front"]
"""

def caddy_config(*routes: tuple[str, str | tuple[str, ...]]) -> bytes:
    """Caddy's JSON configuration answering on each host, forwarding it to every upstream
    named, or answering it itself where none is."""
    def handled(dials: str | tuple[str, ...]) -> list[dict]:
        named = dials if isinstance(dials, tuple) else (dials,) if dials else ()
        if not named:
            return [{"handler": "static_response", "status_code": 404}]
        return [{"handler": "reverse_proxy", "upstreams": [{"dial": dial} for dial in named]}]

    return json.dumps({"apps": {"http": {"servers": {"srv0": {"routes": [
        {"match": [{"host": [host]}],
         "handle": [{"handler": "subroute", "routes": [{"handle": handled(dials)}]}]}
        for host, dials in routes
    ]}}}}}, indent=2).encode() + b"\n"


CADDY_ADAPTER = (b'\n[[service]]\nid = "caddy-adapter"\nimage = "ghcr.io/lemonfiber/caddy-adapter"\n'
                 b'tag = "0.18.0"\nreaches = ""\nasks_for = "Nothing"\nspeaks = ["proxy.front@1"]\n'
                 b'fronts = "caddy"\nprovides = ["proxy.front"]\n')

CADDY_CONFIG = caddy_config(("watch.home.local", "jellyfin:8096"), ("sabnzbd.home.local", "sabnzbd:8080"))

TREES = {
    "sabnzbd": {
        "plugin.toml": SAB,
        "config/sabnzbd/sabnzbd.ini": b"[misc]\nport = 8080\n",
        "recordings/sabnzbd/queue.json": b'{"status": 200}\n',
    },
    "jellyfin": {
        "plugin.toml": JELLY,
        "conformance/media.serve.json": b"{}\n",
    },
    "caddy": {
        "plugin.toml": CADDY,
        "config/caddy/caddy.json": CADDY_CONFIG,
    },
}

STACK = """schema = 2

[[profile]]
id          = "usenet"
name        = "Usenet"
description = "Usenet downloading"
protocol    = "usenet"

[[profile]]
id          = "media"
name        = "Media"
description = "Serving the library"

[[form]]
id          = "dl"
name        = "Download"
description = "Download from Usenet"
profiles    = ["usenet"]

[[form]]
id          = "full"
name        = "Everything"
description = "All of it"
profiles    = ["usenet", "media"]

[[wiring]]
by        = "jellyfin"
asks      = "download.usenet"
filled_by = "sabnzbd"
why       = "The one download client here."

[[wiring]]
by  = "sabnzbd"
to  = "jellyfin"
why = "It is about that service."

[[removed]]
id          = "readarr"
removed_in  = "0.1.0"
reason      = "Discontinued upstream."
replaced_by = "sabnzbd"

"""


def keys_for(files: dict[str, bytes]) -> list[dict]:
    """The key the train writes for each image lemonfiber builds that a tree's manifest runs."""
    return [{"service": service["id"], "issuer": keyed.ISSUER, "subject": SUBJECT}
            for service in sorted(keyed.owned(bundle.parsed(files["plugin.toml"])), key=lambda one: one["id"])]


def pinned(name: str, files: dict[str, bytes], **fields: object) -> dict:
    """A schema 2 pin for a tree, with its digests and the keys the train writes taken from it."""
    pin = {
        "id": name,
        "origin": f"https://github.com/lemonfiber/plugin-{name}",
        "revision": "1" * 40,
        "manifest": index.digest(files["plugin.toml"]),
        "tree": tree.digest(list(files.items())),
        "fills": [],
        "stage": "assembled",
        "profile": "media",
        "last_release": "2026-01-01",
    }
    keys = keys_for(files)
    return {**pin, **({"key": keys} if keys else {}), **fields}


PINS = {
    "sabnzbd": pinned("sabnzbd", TREES["sabnzbd"], fills=["download.usenet"], profile="usenet"),
    "jellyfin": pinned("jellyfin", TREES["jellyfin"], release="0.18.0", fills=["media.serve", "identity.source"],
                       stage="installed"),
    "caddy": pinned("caddy", TREES["caddy"], fills=["proxy.front"]),
}


def stack_of(pins: dict[str, dict]) -> str:
    return STACK + bundle.rendered(list(pins.values()), 2)


def laid(directory: pathlib.Path, trees: dict[str, dict[str, bytes]]) -> dict[str, pathlib.Path]:
    """Copies of `trees` under `directory`, as the bundle holds them."""
    for name, files in trees.items():
        for path, content in files.items():
            (directory / name / path).parent.mkdir(parents=True, exist_ok=True)
            (directory / name / path).write_bytes(content)
    return bundle.copies(directory, 2)


def offline(text: str, trees: dict[str, dict[str, bytes]] | None = None) -> list[str]:
    """Every problem the bundle `text` and copies of `trees` have, with nothing fetched."""
    with tempfile.TemporaryDirectory() as box:
        try:
            read = bundle.read(text)
        except bundle.Refusal as refusal:
            return refusal.problems
        held = laid(pathlib.Path(box), TREES if trees is None else trees)
        unpaired = bundle.paired(read.pins, held, 2)
        if unpaired:
            return unpaired
        return [line for lines in bundle.offline_problems(read, held).values() for line in lines]


def edited(name: str, edits: dict[str, tuple[bytes, bytes]]) -> tuple[str, dict[str, dict[str, bytes]]]:
    """The bundle and its copies with files of one tree changed, a file it lacks written from
    nothing, the pin following them."""
    trees = {key: dict(files) for key, files in TREES.items()}
    for path, (old, new) in edits.items():
        trees[name][path] = trees[name].get(path, b"").replace(old, new)
    pins = dict(PINS)
    kept = {key: value for key, value in PINS[name].items() if key not in ("manifest", "tree", "id", "key")}
    pins[name] = pinned(name, trees[name], **kept)
    return stack_of(pins), trees


def changed(name: str, path: str, old: bytes, new: bytes) -> tuple[str, dict[str, dict[str, bytes]]]:
    """The bundle and its copies with one file of one tree changed, the pin following it."""
    return edited(name, {path: (old, new)})


def added(name: str, path: str, content: bytes) -> tuple[str, dict[str, dict[str, bytes]]]:
    """The bundle and its copies with one file added to one tree, the pin following it."""
    return edited(name, {path: (b"", content)})


FENCE = f"""[fence]
image  = "ghcr.io/lemonfiber/fence"
tag    = "0.18.0"
digest = "sha256:{"a" * 64}"

"""


EGRESS = f"""[egress]
image  = "ghcr.io/lemonfiber/egress"
tag    = "0.20.0"
digest = "sha256:{"b" * 64}"

"""


def egress_shapes() -> list[Case]:
    """`read` of the egress image the bundle pins apart from its parts, held as the fence's is."""
    good = STACK + FENCE + EGRESS + bundle.rendered(list(PINS.values()), 2)
    refused = [
        ("an egress image published elsewhere refused",
         good.replace('"ghcr.io/lemonfiber/egress"', '"ghcr.io/else/egress"')),
        ("an egress image at the fence's path refused",
         good.replace('"ghcr.io/lemonfiber/egress"', '"ghcr.io/lemonfiber/fence"')),
        ("an egress tag with its v refused", good.replace('"0.20.0"\ndigest', '"v0.20.0"\ndigest')),
        ("a short egress commit tag refused", good.replace('"0.20.0"\ndigest', '"main-0a638820654"\ndigest')),
        ("an egress digest that is not one refused", good.replace(f'"sha256:{"b" * 64}"', '"sha256:abc"')),
        ("an egress saying more refused", good.replace('tag    = "0.20.0"\n', 'tag    = "0.20.0"\nsize = "1"\n')),
        ("an egress at schema 1 refused", EMPTY + '\n[egress]\nimage = "ghcr.io/lemonfiber/egress"\n'),
    ]
    read = bundle.read(good)
    return [
        ("an egress image pinned beside the fence's is read", False, refuses(lambda: bundle.read(good))),
        ("the egress image is read as pinned", True,
         read.images.get("egress") == {"image": "ghcr.io/lemonfiber/egress", "tag": "0.20.0",
                                       "digest": f"sha256:{'b' * 64}"}),
        ("an egress commit image is read", False,
         refuses(lambda: bundle.read(good.replace('"0.20.0"\ndigest', '"main-0a6388206544"\ndigest')))),
        *((what, True, refuses(lambda text=text: bundle.read(text))) for what, text in refused),
    ]


def fence_shapes() -> list[Case]:
    """`read` of the image the bundle pins apart from its parts, against each shape it refuses."""
    good = STACK + FENCE + bundle.rendered(list(PINS.values()), 2)
    refused = [
        ("a fence image published elsewhere refused", good.replace('"ghcr.io/lemonfiber/fence"', '"ghcr.io/else/fence"')),
        ("a fence tag with its v refused", good.replace('"0.18.0"\ndigest', '"v0.18.0"\ndigest')),
        ("a pre-release fence tag refused", good.replace('"0.18.0"\ndigest', '"0.18.0-beta.1"\ndigest')),
        ("a short fence commit tag refused", good.replace('"0.18.0"\ndigest', '"main-8de8b3aa2b2"\ndigest')),
        ("a long fence commit tag refused", good.replace('"0.18.0"\ndigest', '"main-8de8b3aa2b245"\ndigest')),
        ("an upper-case fence commit tag refused", good.replace('"0.18.0"\ndigest', '"main-8DE8B3AA2B24"\ndigest')),
        ("a fence commit tag of another branch refused", good.replace('"0.18.0"\ndigest', '"dev-8de8b3aa2b24"\ndigest')),
        ("a bare fence commit refused", good.replace('"0.18.0"\ndigest', '"8de8b3aa2b24"\ndigest')),
        ("a fence digest that is not one refused", good.replace(f'"sha256:{"a" * 64}"', '"sha256:abc"')),
        ("a fence with no digest refused", good.replace(f'digest = "sha256:{"a" * 64}"\n', "")),
        ("a fence saying more refused", good.replace('tag    = "0.18.0"\n', 'tag    = "0.18.0"\nsize = "1"\n')),
        ("a fence that is not a table refused", good.replace(FENCE, 'fence = "ghcr.io/lemonfiber/fence"\n\n')),
        ("a fence at schema 1 refused", EMPTY + '\n[fence]\nimage = "ghcr.io/lemonfiber/fence"\n'),
        ("a fence after the pins refused", STACK + bundle.rendered(list(PINS.values()), 2) + "\n" + FENCE),
    ]
    read = bundle.read(good)
    return [
        ("a fence image pinned beside the parts is read", False, refuses(lambda: bundle.read(good))),
        ("the fence image is read as pinned", True,
         read.images == {"fence": {"image": "ghcr.io/lemonfiber/fence", "tag": "0.18.0", "digest": f"sha256:{'a' * 64}"}}),
        ("a fence commit image is read", False,
         refuses(lambda: bundle.read(good.replace('"0.18.0"\ndigest', '"main-8de8b3aa2b24"\ndigest')))),
        ("a bundle without a fence pins none", True, bundle.read(stack_of(PINS)).images == {}),
        *((what, True, refuses(lambda text=text: bundle.read(text))) for what, text in refused),
    ]


def tree_refusals() -> list[tuple[str, str, tuple[str, dict]]]:
    """Each way a schema 2 copy can fail its pin or the contract, what is said of it, and the
    bundle and copies, each pin following its digests."""
    return [
        ("an assembled plugin of two services refused", 'declares 2 services, not exactly one',
         changed("sabnzbd", "plugin.toml", b"[[claim]]", b'[[service]]\nid = "extra"\nreaches = ""\n'
                 b'asks_for = "x"\n\n[[claim]]')),
        ("an assembled plugin declaring no service refused", 'declares 0 services, not exactly one',
         changed("sabnzbd", "plugin.toml", b"[[service]]", b"[[retired]]")),
        ("an assembled plugin that speaks a contract refused", "service 'sabnzbd' speaks",
         changed("sabnzbd", "plugin.toml", b'provides = ["download.usenet"]',
                 b'provides = ["download.usenet"]\nspeaks = ["download.usenet@1"]')),
        ("an assembled plugin whose one service is another's refused", "its one service is 'nzb', not 'sabnzbd'",
         changed("sabnzbd", "plugin.toml", b'id = "sabnzbd"\nimage', b'id = "nzb"\nimage')),
        ("an assembled plugin's claim recorded outside recordings/<id>/ refused", 'outside recordings/sabnzbd/',
         changed("sabnzbd", "plugin.toml", b'"recordings/sabnzbd/queue.json"', b'"config/sabnzbd/sabnzbd.ini"')),
        ("an installed plugin declaring no service of its id refused", "declares no service 'jellyfin' to take the part's place",
         changed("jellyfin", "plugin.toml", b'id = "jellyfin"\nimage', b'id = "jelly"\nimage')),
        ("an installed plugin's service not replacing its id refused", 'jellyfin.replaces is None',
         changed("jellyfin", "plugin.toml", b'replaces = "jellyfin"\n', b"")),
        ("an installed plugin naming an in-process adapter refused", 'jellyfin-adapter.api',
         changed("jellyfin", "plugin.toml", b'fronts = "jellyfin"', b'fronts = "jellyfin"\napi = { kind = "x" }')),
        ("replaces naming another id refused", "caddy.replaces 'x' is not its own id",
         changed("caddy", "plugin.toml", b'provides = ["proxy.front"]', b'provides = ["proxy.front"]\nreplaces = "x"')),
        *((f"a copy declaring a [[{table}]] refused", f"declares [[{table}]], which only the bundle declares",
           changed("caddy", "plugin.toml", b"[[service]]", f'[[{table}]]\nid = "x"\n\n[[service]]'.encode()))
          for table in parts.STACK_ONLY),
        ("a copy declaring another [plugin].id refused", "[plugin].id 'proxy', not 'caddy'",
         changed("caddy", "plugin.toml", b'id = "caddy"\nupstream', b'id = "proxy"\nupstream')),
        ("a service without asks_for refused", 'does not declare both reaches and asks_for',
         changed("caddy", "plugin.toml", b'asks_for = "Nothing"\n', b"")),
        ("a blank asks_for refused", 'caddy.asks_for is blank',
         changed("caddy", "plugin.toml", b'asks_for = "Nothing"', b'asks_for = ""')),
        ("critical without the egress guard's shape refused", 'critical without shape',
         changed("caddy", "plugin.toml", b'"optional"', b'"critical"')),
        ("forms that are not the profile's closures refused", "[plugin].forms is ['dl']",
         changed("sabnzbd", "plugin.toml", b'forms = ["dl", "full"]', b'forms = ["dl"]')),
        ("a licence that is not OSI refused", "'Plex-EULA' is not an OSI identifier",
         changed("caddy", "plugin.toml", b'"Apache-2.0"', b'"Plex-EULA"')),
        ("lemonfiber's own image under another licence refused", 'carries Hippocratic-3.0',
         changed("jellyfin", "plugin.toml", b'"https://github.com/jellyfin/jellyfin"',
                 b'"https://github.com/lemonfiber/plugin-jellyfin"')),
        ("a built image not tagged at the release refused", "not the pinned release '0.18.0'",
         changed("jellyfin", "plugin.toml", b'tag = "0.18.0"', b'tag = "main-0123456789ab"')),
        ("a fill nothing provides refused", "fills 'proxy.front'",
         changed("caddy", "plugin.toml", b'provides = ["proxy.front"]', b"provides = []")),
        ("a service id reserved twice refused", "id 'caddy' is reserved by caddy and jellyfin",
         changed("jellyfin", "plugin.toml", b'id = "jellyfin-adapter"', b'id = "caddy"')),
        ("a port reserved twice refused", "port '8096' is reserved by caddy and jellyfin",
         changed("caddy", "plugin.toml", b"port = 80", b"port = 8096")),
        ("a hostname reserved twice refused", "hostname 'jellyfin' is reserved by caddy and jellyfin",
         changed("caddy", "plugin.toml", b'provides = ["proxy.front"]',
                 b'provides = ["proxy.front"]\n\n[[wiring]]\nhostname = "jellyfin"')),
        ("a hostname the proxy's configuration answers on, taken by another, refused", "hostname 'jellyfin' is reserved by caddy and jellyfin",
         changed("caddy", "config/caddy/caddy.json", CADDY_CONFIG, caddy_config(("jellyfin.home.local", "nowhere:1")))),
        ("a hostname a Traefik configuration answers on, taken by another, refused", "hostname 'jellyfin' is reserved by caddy and jellyfin",
         added("caddy", "config/caddy/dynamic.toml",
               b'[http.routers.r]\nrule = "Host(`jellyfin.home.local`)"\nservice = "s"\n'
               b'[http.services.s.loadBalancer]\nservers = [{ url = "http://nowhere:1" }]\n')),
        ("a hostname the proxy's configuration answers on is read where the plugin's adapter provides the proxy",
         "hostname 'jellyfin' is reserved by caddy and jellyfin",
         edited("caddy", {
             "plugin.toml": (b'provides = ["proxy.front"]\n', CADDY_ADAPTER),
             "config/caddy/caddy.json": (CADDY_CONFIG, caddy_config(("jellyfin.home.local", "nowhere:1"))),
         })),
        ("a hostname the proxy forwards to two plugins' services is the proxy's, taken by another refused",
         "hostname 'jellyfin' is reserved by caddy and jellyfin",
         changed("caddy", "config/caddy/caddy.json", CADDY_CONFIG,
                 caddy_config(("jellyfin.home.local", ("jellyfin:8096", "sabnzbd:8080"))))),
        ("a placeholder holding anything is read as a proxy configuration and refused",
         "config/caddy/.gitkeep cannot be read for the hosts it answers on: it is in no format",
         added("caddy", "config/caddy/.gitkeep", b'{"routes": [{"handle": []}]}\n')),
        ("a proxy configuration in a format no reader reads refused", "config/caddy/Caddyfile cannot be read for the hosts it answers on: it is in no format",
         added("caddy", "config/caddy/Caddyfile", b"jellyfin.{$DOMAIN} { reverse_proxy nowhere:1 }\n")),
        ("a proxy configuration that does not parse refused", "config/caddy/caddy.json cannot be read",
         changed("caddy", "config/caddy/caddy.json", CADDY_CONFIG, b"{")),
        ("a wiring by a plugin that does not ask it refused", "asks no 'download.usenet'",
         changed("jellyfin", "plugin.toml", b'capability = "download.usenet"', b'capability = "indexer.search"')),
        ("a wiring by a plugin that asks each refused", 'of each filler',
         changed("jellyfin", "plugin.toml", b'capability = "download.usenet"',
                 b'capability = "download.usenet"\neach = true')),
        ("a filled_by that does not fill the capability refused", 'sabnzbd neither provides nor speaks',
         changed("sabnzbd", "plugin.toml", b'provides = ["download.usenet"]', b'provides = ["download.torrent"]')),
        ("a wiring to a service of no pinned plugin refused", "to 'plex' is no service of a pinned plugin",
         (stack_of(PINS).replace('to  = "jellyfin"', 'to  = "plex"'), TREES)),
        ("a filled_by of no pinned plugin refused", "filled_by 'nzbget' is no service of a pinned plugin",
         (stack_of(PINS).replace('filled_by = "sabnzbd"', 'filled_by = "nzbget"'), TREES)),
    ]


UPSTREAM_BUILT = (b'image = "docker.io/library/caddy"\ntag = "2.11.6"',
                  b'image = "ghcr.io/lemonfiber/caddy"\ntag = "main-0123456789ab"')


def upstream_built(adapter: bool, **fields: object) -> tuple[str, dict[str, dict[str, bytes]]]:
    """The bundle and its copies with Caddy running the image `lemonfiber-caddy` builds for it, at
    a commit, beside its adapter at the release or alone, its pin naming the release (OPS-R93)."""
    trees = {key: dict(files) for key, files in TREES.items()}
    trees["caddy"]["plugin.toml"] = (trees["caddy"]["plugin.toml"].replace(*UPSTREAM_BUILT)
                                     + (b'replaces = "caddy"\n' + CADDY_ADAPTER if adapter else b""))
    kept = {key: value for key, value in PINS["caddy"].items() if key not in ("manifest", "tree", "id")}
    pin = pinned("caddy", trees["caddy"], **{**kept, "release": "0.18.0", "stage": "installed", **fields})
    return stack_of({**PINS, "caddy": pin}), trees


def upstream_held() -> list[Case]:
    """The image a repository of its own builds for a plugin is pinned at a commit under the
    plugin's release, and the image of the plugin's id is held to it where that repository is
    the plugin's origin (OPS-R86, OPS-R93)."""
    own = {"origin": "https://github.com/lemonfiber/lemonfiber-caddy"}
    return [
        ("a release holds beside the image a repository of its own builds, at a commit", True,
         offline(*upstream_built(True)) == []),
        ("the image of its id is held to the release where its origin builds it", True,
         any("the image service 'caddy' is tagged 'main-0123456789ab'" in line
             for line in offline(*upstream_built(True, **own)))),
        ("a plugin running only the image a repository of its own builds builds no image", True,
         any("it builds no image" in line for line in offline(*upstream_built(False)))),
    ]


def trees_held() -> list[Case]:
    """Each schema 2 copy against its pin and the contract, offline (ARCH-R266, ARCH-R267, ARCH-R269)."""
    good = stack_of(PINS)
    stray = {key: dict(files) for key, files in TREES.items()}
    stray["caddy"]["notes.md"] = b"no\n"
    unpinned = {key: dict(files) for key, files in TREES.items()}
    unpinned["caddy"]["config/caddy/caddy.json"] += b"\n"
    released_without_image = stack_of({**PINS, "caddy": {**PINS["caddy"], "release": "0.18.0"}})
    unbuilt_jelly = changed("jellyfin", "plugin.toml", b'"ghcr.io/lemonfiber/plugin-jellyfin"',
                            b'"docker.io/jellyfin/adapter"')
    return [
        ("copies that are their pins' trees hold", True, offline(good) == []),
        ("a hostname the proxy answers on for the service holding it is not taken twice", True, offline(
            *changed("caddy", "config/caddy/caddy.json", CADDY_CONFIG,
                     caddy_config(("jellyfin.home.local", "jellyfin:8096")))) == []),
        *((what, True, any(said in line for line in offline(*case))) for what, said, case in tree_refusals()),
        ("an empty placeholder in a proxy's configuration is no configuration", True,
         offline(*added("caddy", "config/caddy/.gitkeep", b"")) == []),
        ("a file in a copy outside the plugin's tree refused", True, bool(offline(good, stray))),
        ("a copy whose tree is not its pin's refused", True, bool(offline(good, unpinned))),
        ("a release named by a plugin that builds no image refused", True, bool(offline(released_without_image))),
        ("a pin of an image-building plugin may name no release", True, offline(
            stack_of({**PINS, "jellyfin": {k: v for k, v in PINS["jellyfin"].items() if k != "release"}})) == []),
        ("a release names a plugin that builds an image", True, bool(offline(*unbuilt_jelly))),
        ("a copy no pin names refused", True,
         bool(offline(stack_of({k: v for k, v in PINS.items() if k != "caddy"})))),
        *upstream_held(),
        *fenced_held(),
        *egressed_held(),
    ]


def fenced_held() -> list[Case]:
    """A fenced service against the fence image the bundle pins, or does not (ARCH-R363)."""
    text, trees = changed("sabnzbd", "plugin.toml", b'provides = ["download.usenet"]\n',
                          b'provides = ["download.usenet"]\nnetwork = { fenced = true }\n')
    with_fence = text.replace("\n[[plugin]]", "\n" + FENCE + "[[plugin]]", 1)
    said = "its service 'sabnzbd' is fenced, and the bundle pins no [fence] image"
    return [
        ("a fenced service with no fence image pinned refused", True, said in offline(text, trees)),
        ("a fenced service beside a pinned fence image holds", True, offline(with_fence, trees) == []),
        ("a fence image pinned for no fenced service holds", True,
         offline(stack_of(PINS).replace("\n[[plugin]]", "\n" + FENCE + "[[plugin]]", 1)) == []),
    ]


def egressed_held() -> list[Case]:
    """A service declaring egress against the egress image the bundle pins, or does not (ARCH-R498)."""
    text, trees = changed("sabnzbd", "plugin.toml", b'provides = ["download.usenet"]\n',
                          b'provides = ["download.usenet"]\negress = { hosts = [] }\n')
    with_egress = text.replace("\n[[plugin]]", "\n" + EGRESS + "[[plugin]]", 1)
    said = "its service 'sabnzbd' declares egress, and the bundle pins no [egress] image"
    return [
        ("a service declaring egress with no egress image pinned refused", True, said in offline(text, trees)),
        ("a service declaring egress beside a pinned egress image holds", True, offline(with_egress, trees) == []),
        ("an egress image pinned for no service declaring egress holds", True,
         offline(stack_of(PINS).replace("\n[[plugin]]", "\n" + EGRESS + "[[plugin]]", 1)) == []),
    ]


def tree_moves() -> list[Case]:
    """`released` and `moved_tree` at schema 2: the release is every built image's tag."""
    read = bundle.read(stack_of(PINS))
    with tempfile.TemporaryDirectory() as box:
        source = pathlib.Path(box)
        laid(source, {"jellyfin": TREES["jellyfin"], "caddy": TREES["caddy"]})
        to, files = bundle.moved_tree(PINS["jellyfin"], "f" * 40, source / "jellyfin", read)
        unbuilt = refuses(lambda: bundle.moved_tree(PINS["caddy"], "f" * 40, source / "caddy", read))
        text, trees = upstream_built(True)
        laid(source / "beside", {"caddy": trees["caddy"]})
        moving = next(pin for pin in bundle.read(text).pins if pin["id"] == "caddy")
        beside, _ = bundle.moved_tree(moving, "f" * 40, source / "beside" / "caddy", read)
    return [
        ("a move takes the release from the images the plugin builds", True, to["release"] == "0.18.0"),
        ("a move takes the revision and both digests", True,
         (to["revision"], to["manifest"], to["tree"]) == ("f" * 40, PINS["jellyfin"]["manifest"],
                                                          PINS["jellyfin"]["tree"])),
        ("a move carries the tree", True, [path for path, _ in files] == sorted(TREES["jellyfin"])),
        ("a plugin that builds no image is not moved by the train", True, unbuilt),
        ("a move takes the release from its adapter, not the image a repository of its own builds",
         True, beside["release"] == "0.18.0"),
    ]


def keys_held() -> list[Case]:
    """The keys a pin carries (F5-R17): written as tables of their own, read in a shape
    lemonfiber reads, one the train writes for each image lemonfiber builds, and moved with
    the tree that built it."""
    jellyfin = PINS["jellyfin"]
    manifest = bundle.parsed(TREES["jellyfin"]["plugin.toml"])
    upstream = {"service": "jellyfin", "issuer": keyed.ISSUER,
                "subject": "https://github.com/jellyfin/jellyfin/.github/workflows/release.yml@refs/tags/v10.10.7"}

    def with_keys(keys: list[dict]) -> str:
        return stack_of({**PINS, "jellyfin": {**jellyfin, "key": keys}})

    trained = jellyfin["key"]
    other = [{**trained[0], "subject": f"{keyed.SPEC_WORKFLOWS}gates.yml@{A_COMMIT}"}]
    with tempfile.TemporaryDirectory() as box:
        source = pathlib.Path(box)
        laid(source, {"jellyfin": TREES["jellyfin"]})
        read = bundle.read(stack_of(PINS))
        moved, _ = bundle.moved_tree({**jellyfin, "key": [upstream]}, "f" * 40, source / "jellyfin", read)
    return [
        ("a pin's keys are written as its own tables after it", True,
         '[[plugin.key]]\nservice = "jellyfin-adapter"' in stack_of(PINS)),
        ("a pin's keys are read back as written", True,
         next(pin for pin in bundle.read(stack_of(PINS)).pins if pin["id"] == "jellyfin")["key"] == trained),
        ("a pin carrying the key of each image lemonfiber builds holds", True, offline(stack_of(PINS)) == []),
        ("a pin without the key of an image lemonfiber builds refused", True,
         any("carries 0 keys the train writes" in line for line in offline(with_keys([])))),
        ("a key whose subject is no publishing workflow of lemonfiber/spec refused", True,
         any("carries 0 keys the train writes" in line for line in offline(with_keys(other)))),
        ("a key for a service the manifest does not declare refused", True,
         any("service 'kavita'" in line for line in offline(with_keys([*trained, {**upstream, "service": "kavita"}])))),
        ("a key in no shape lemonfiber reads refused", True,
         any("[[plugin.key]] 1" in line for line in offline(with_keys([{"service": "jellyfin", "pem": "x"}])))),
        ("a move writes the key of each image lemonfiber builds and keeps those a person named", True,
         moved["key"] == [upstream, *trained]),
        ("a pin whose keys are the ones read from the trees that built its images holds", True,
         bundle.written_keys_problems(jellyfin, manifest) == []),
        ("a pin whose key is not the one read from the tree that built its image refused", True,
         bundle.written_keys_problems({**jellyfin, "key": other}, manifest) != []),
    ]


def committed(origin: pathlib.Path, files: dict[str, bytes]) -> str:
    """A repository at `origin` whose default branch holds `files`, and its commit."""
    git = ("git", "-c", "user.name=self-test", "-c", "user.email=self-test@invalid",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null")
    origin.mkdir(parents=True)
    check.ran("git", "init", "--quiet", "--initial-branch=main", at=origin)
    for path, content in files.items():
        (origin / path).parent.mkdir(parents=True, exist_ok=True)
        (origin / path).write_bytes(content)
    check.ran("git", "add", "--all", at=origin)
    check.ran(*git, "commit", "--quiet", "-m", "tree", at=origin)
    return check.ran("git", "rev-parse", "HEAD", at=origin).stdout.strip()


@contextlib.contextmanager
def served(origin: pathlib.Path, address: str):
    """Fetches of `address` served from `origin`, as a forge would serve them."""
    said = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{origin}.insteadOf", "GIT_CONFIG_VALUE_0": address}
    kept = {key: os.environ.get(key) for key in said}
    os.environ.update(said)
    try:
        yield
    finally:
        for key, value in kept.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def tree_apply() -> list[Case]:
    """`applied` at schema 2, against an origin served locally: the train's whole move."""
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        moved_files = {**TREES["jellyfin"], "conformance/media.serve.json": b'{"moved": true}\n'}
        revision = committed(root / "origin", {**moved_files, "README.md": b"# not carried\n"})
        catalogue = root / "catalogue"
        held = catalogue / "plugins"
        laid(held, TREES)
        (catalogue / bundle.BUNDLE_FILE).write_text(stack_of(PINS), encoding="utf-8")
        with served(root / "origin", PINS["jellyfin"]["origin"]), contextlib.redirect_stderr(io.StringIO()):
            moves = bundle.applied(("jellyfin", revision), PINS["jellyfin"]["origin"], None,
                                   catalogue / bundle.BUNDLE_FILE, held)
            pinned_now = next(one for one in bundle.read(
                (catalogue / bundle.BUNDLE_FILE).read_text(encoding="utf-8")).pins if one["id"] == "jellyfin")
            kept, check.holds = check.holds, lambda source, carried=None: (False, ["FAIL claim jellyfin:media.serve probe items"])
            try:
                refuted = bundle.held_to_origin(pinned_now, held / "jellyfin")
                check.holds = lambda source, carried=None: (True, [f"carried {carried}"])
                same = bundle.held_to_origin(pinned_now, held / "jellyfin")
                (held / "jellyfin" / "conformance" / "media.serve.json").write_bytes(b"{}\n")
                drifted = bundle.held_to_origin(pinned_now, held / "jellyfin")
            finally:
                check.holds = kept
            (held / "jellyfin" / "conformance" / "media.serve.json").write_bytes(moved_files["conformance/media.serve.json"])
        after = bundle.read((catalogue / bundle.BUNDLE_FILE).read_text(encoding="utf-8"))
        copied = sorted(str(path.relative_to(held / "jellyfin")) for path in
                        (held / "jellyfin").rglob("*") if path.is_file())
        theirs = [(path, content) for path, content in moved_files.items()]
        with contextlib.redirect_stdout(io.StringIO()):
            holds = bundle.offline_holds(after, bundle.copies(held, 2)) == 0
    pin = next(one for one in after.pins if one["id"] == "jellyfin")
    return [
        ("the train moves an image-building plugin to the merged revision", True,
         [move["id"] for move in moves] == ["jellyfin"] and pin["revision"] == revision),
        ("the moved pin names the origin's tree", True, pin["tree"] == tree.digest(theirs)),
        ("the copy is the origin's tree and nothing else of it", True, copied == sorted(moved_files)),
        ("the moved bundle holds offline", True, holds),
        ("a copy that is its origin's tree holds, carrying the tree but its manifest", True,
         same == (True, ["the copy is the origin's tree at the pinned revision",
                         "carried ['conformance/media.serve.json']"])),
        ("a copy whose claims its recordings refute is refused, naming what refuted them", True,
         refuted == (False, ["the copy is the origin's tree at the pinned revision",
                             "FAIL claim jellyfin:media.serve probe items"])),
        ("a copy that differs from its origin's tree is refused at the path", True,
         drifted == (False, ["conformance/media.serve.json differs from the origin's"])),
        ("a copy and its origin that differ are named at the path", True,
         bundle.differing([("a", b"1"), ("b", b"2")], [("a", b"1"), ("b", b"3"), ("c", b"4")])
         == ["b differs from the origin's", "c is in the origin's tree and not in the copy"]),
    ]


UPSTREAM_DIGEST = "sha256:" + "3a" * 32
BUILT_ON_UPSTREAM = f"FROM docker.io/jellyfin/jellyfin:10.10.7@{UPSTREAM_DIGEST}\nUSER 1000:1000\n".encode()
BUILT_ON_A_BASE = f"FROM gcr.io/distroless/static@{UPSTREAM_DIGEST}\n".encode()


def first_pins() -> list[Case]:
    """A built part's revision still running what its `Dockerfile` builds on is neither moved to
    nor held: only one running the image it builds reaches the bundle (ARCH-R285)."""
    read = bundle.read(stack_of(PINS))
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        trees = {name: {**TREES["jellyfin"], "Dockerfile": dockerfile} for name, dockerfile in (
            ("upstream", BUILT_ON_UPSTREAM), ("base", BUILT_ON_A_BASE),
            ("untagged", b"FROM docker.io/jellyfin/jellyfin\n"))}
        laid(root / "trees", {**trees, "none": TREES["jellyfin"]})
        unshipped = {name: parts.unshipped_problems("jellyfin", bundle.parsed(TREES["jellyfin"]["plugin.toml"]),
                                                    root / "trees" / name)
                     for name in ("upstream", "base", "untagged", "none")}
        own = bundle.parsed(TREES["jellyfin"]["plugin.toml"].replace(
            b'image = "docker.io/jellyfin/jellyfin"', b'image = "ghcr.io/lemonfiber/jellyfin"'))
        refused_move = refuses(lambda: bundle.moved_tree(PINS["jellyfin"], "f" * 40, root / "trees" / "upstream", read))
        moved_beside_a_base, _ = bundle.moved_tree(PINS["jellyfin"], "f" * 40, root / "trees" / "base", read)
        revision = committed(root / "origin", trees["upstream"])
        laid(root / "held", {"jellyfin": TREES["jellyfin"]})
        pinned = {**PINS["jellyfin"], "revision": revision}
        kept, check.holds = check.holds, lambda source, carried=None: (True, [])
        try:
            with served(root / "origin", PINS["jellyfin"]["origin"]), contextlib.redirect_stderr(io.StringIO()):
                held, said = bundle.held_to_origin(pinned, root / "held" / "jellyfin")
        finally:
            check.holds = kept
    return [
        ("the last FROM names the image, its flags, tag, digest and stage aside", True,
         [parts.built_on(text) for text in (
             f"FROM rust@{UPSTREAM_DIGEST} AS build\nFROM --platform=$BUILDPLATFORM caddy:2.11.6@{UPSTREAM_DIGEST} AS door\n",
             "from localhost:5000/x/y:1\n", "RUN true\n")] == ["caddy", "localhost:5000/x/y", None]),
        ("a part still running what its Dockerfile builds on ships nothing, at any digest", True,
         bool(unshipped["upstream"]) and bool(unshipped["untagged"])
         and "ghcr.io/lemonfiber/jellyfin" in unshipped["upstream"][0]),
        ("a Dockerfile building on another image, or none, ships", True,
         unshipped["base"] == [] and unshipped["none"] == []),
        ("a part running the image it builds ships", True,
         parts.unshipped_problems("jellyfin", own, root) == []),
        ("the train does not move a pin to a revision before its first pin", True, refused_move),
        ("the train moves a pin to a revision building on another image", True,
         moved_beside_a_base["revision"] == "f" * 40),
        ("a pin of a revision before its first pin does not hold", True,
         held is False and any("ships only once" in line for line in said)),
    ]


def self_test() -> int:
    """Each rule, against the shape it exists to refuse."""
    import test_proxied
    import test_rolling
    import test_stack
    import test_targets

    failures = 0
    kept, keyed.identity = keyed.identity, lambda origin, tag: SUBJECT
    try:
        cases = (*shapes(), *pairs(), *held_copies(), *moves(), *bindings(), *vector(), *escapes(),
                 *test_stack.cases(), *fence_shapes(), *egress_shapes(), *trees_held(), *test_proxied.cases(),
                 *tree_moves(), *tree_apply(), *keys_held(), *test_targets.cases(), *first_pins(),
                 *test_rolling.cases(), *keyed.cases())
    finally:
        keyed.identity = kept
    for what, expected, got in cases:
        print(f"  {'ok  ' if expected == got else 'FAIL'} {what}")
        failures += expected != got
    print("\nself-test passed." if not failures else f"\n{failures} rule(s) did not refuse.")
    return 1 if failures else 0
