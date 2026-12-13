#!/usr/bin/env python3
"""The entries, and what an entry is allowed to say.

An entry is an origin and the revision of it somebody read (`REPO-R60`). It is not a
copy of the plugin: the manifest, the recordings and the proofs belong to the
repository the entry points at, and a second copy here would be a second answer to
*what does this plugin declare*, with nothing to say which of the two an operator
installed.

So there is very little to check, and all of it is about the pointer rather than about
the plugin. What the plugin declares is checked by `check.py`, against the revision
this names.

The one thing an entry says about the plugin itself is who signs its pinned images
(`F5-R16`): each `[[plugin.key]]` names the service whose image it signs, and is a
P-256 public key as SPKI PEM or a Sigstore keyless identity as the OIDC issuer, the
subject its certificate names and the source repository it names the build as running in. lemonfiber checks each pinned image against the keys
named for its service at install, and trusts them only from the index
the catalogue signs (`F5-R17`), so a key lemonfiber cannot read is refused here, by entry
and by key, rather than found unreadable on an operator's machine.

Run:  python3 registry/entry.py            # read and check every entry
      python3 registry/entry.py --self-test
"""

from __future__ import annotations

import argparse
import base64
import binascii
import pathlib
import re
import sys
import tomllib
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"

SCHEMA = 1

# The permitted keys, and nothing else. A key this does not know is refused by name
# rather than ignored, because an entry carrying a field the catalogue does not read
# is an author believing something is in force that is not.
REQUIRED = ("id", "origin", "revision")
OPTIONAL = ("note", "key")

#: What one `[[plugin.key]]` says beside the service it names, in each of the two shapes
#: lemonfiber reads.
SERVICE = "service"
PEM = ("pem",)
IDENTITY = ("issuer", "repository", "subject")

#: What an SPKI-wrapped P-256 public key carries before its point, as lemonfiber's
#: `P256_SPKI_PREFIX` holds it, and the length of the uncompressed point after it.
P256_SPKI_PREFIX = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200")
P256_POINT = 65

ID = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")


class Refusal(Exception):
    """One entry, refused, with where and why."""


def entries(directory: pathlib.Path | None = None) -> list[dict]:
    """Every entry, in the order a reader meets them."""
    where = PLUGINS if directory is None else directory
    if not where.is_dir():
        return []
    return [read(path) for path in sorted(where.glob("*.toml"))]


def read(path: pathlib.Path) -> dict:
    """One entry file, or a refusal naming the file and the field."""
    try:
        held = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as broken:
        raise Refusal(f"{path.name}: not readable as TOML: {broken}") from broken

    if held.get("schema") != SCHEMA:
        raise Refusal(
            f"{path.name}: schema is {held.get('schema')!r}, and this catalogue reads {SCHEMA}"
        )
    plugin = held.get("plugin")
    if not isinstance(plugin, dict):
        raise Refusal(f"{path.name}: has no [plugin] table")

    for field in REQUIRED:
        if field not in plugin:
            raise Refusal(f"{path.name}: [plugin] is missing {field!r}")
    for field in sorted(set(plugin) - set(REQUIRED) - set(OPTIONAL)):
        raise Refusal(
            f"{path.name}: [plugin].{field} is not something an entry says; "
            f"it takes: {', '.join(sorted(set(REQUIRED) | set(OPTIONAL)))}"
        )

    named = plugin["id"]
    if not isinstance(named, str) or ID.match(named) is None:
        raise Refusal(f"{path.name}: [plugin].id {named!r} is not a plugin id")
    if named != path.stem:
        raise Refusal(
            f"{path.name}: registers {named!r}, so the file is {named}.toml — "
            "the name on disk is how two entries for one plugin become one conflict "
            "rather than two rows nobody compared"
        )

    origin(plugin["origin"], path.name)
    revision(plugin["revision"], path.name)
    keys(plugin.get("key", []), path.name)
    return plugin


def origin(where: object, file: str) -> None:
    """Where the plugin is, as something a fetch can be pointed at and a person can read."""
    if not isinstance(where, str):
        raise Refusal(f"{file}: [plugin].origin must be a URL")
    split = urlsplit(where)
    if split.scheme != "https":
        raise Refusal(
            f"{file}: [plugin].origin is {split.scheme or 'schemeless'}, and this reads https. "
            "An ssh remote is an account's, and a catalogue anybody can check out from is not"
        )
    if "@" in split.netloc:
        raise Refusal(f"{file}: [plugin].origin carries credentials, which are not registrable")
    if not split.netloc or not split.path.strip("/"):
        raise Refusal(f"{file}: [plugin].origin {where!r} names no repository")
    if split.query or split.fragment:
        raise Refusal(
            f"{file}: [plugin].origin carries a query or a fragment, and what is fetched "
            "has to be the whole of what was read"
        )


def revision(commit: object, file: str) -> None:
    """The revision that was read — a commit, because a tag is a name somebody can move."""
    if not isinstance(commit, str) or COMMIT.match(commit) is None:
        raise Refusal(
            f"{file}: [plugin].revision {commit!r} is not a full commit. A tag or a branch "
            "would let the tree change after it was read, which is the whole of what "
            "registering it was for"
        )


def keys(named: object, file: str) -> None:
    """Who signs the plugin's pinned images, each one named for a service and in a shape
    lemonfiber reads."""
    if not isinstance(named, list) or not all(isinstance(one, dict) for one in named):
        raise Refusal(f"{file}: [plugin].key must be [[plugin.key]] tables")
    for number, one in enumerate(named, start=1):
        where = f"{file}: [[plugin.key]] {number}"
        service = one.get(SERVICE)
        if not isinstance(service, str) or ID.match(service) is None:
            raise Refusal(f"{where}: service {service!r} is not the id of a service")
        said = tuple(sorted(set(one) - {SERVICE}))
        if said == PEM:
            pem(one["pem"], where)
        elif said == IDENTITY:
            identity(one["issuer"], one["subject"], one["repository"], where)
        else:
            raise Refusal(
                f"{where} says {', '.join(said) or 'nothing'}; a key is either "
                f"{' or '.join(PEM)} alone, or {' and '.join(IDENTITY)}"
            )


def pem(armoured: object, where: str) -> None:
    """A public key as lemonfiber reads it: one PEM block holding a P-256 SPKI key."""
    if not isinstance(armoured, str) or not any(
        line.startswith("-----BEGIN ") for line in armoured.splitlines()
    ):
        raise Refusal(f"{where}: pem is not a PEM block")
    body = "".join(
        "".join(line.split()) for line in armoured.splitlines() if not line.startswith("-----")
    )
    if not body:
        raise Refusal(f"{where}: pem carries no base64 between its markers")
    try:
        der = base64.b64decode(body, validate=True)
    except binascii.Error as broken:
        raise Refusal(f"{where}: pem's base64 does not decode: {broken}") from broken
    if not der.startswith(P256_SPKI_PREFIX) or len(der) != len(P256_SPKI_PREFIX) + P256_POINT:
        raise Refusal(
            f"{where}: pem is not a public key on the P-256 curve, the one curve "
            "lemonfiber checks image signatures with"
        )


def identity(issuer: object, subject: object, source: object, where: str) -> None:
    """A keyless identity: an https OIDC issuer, the subject its certificate names, and the
    https repository its certificate names the build as running in, written as the
    certificate writes it, with no trailing slash or `.git`."""
    if not isinstance(issuer, str) or urlsplit(issuer).scheme != "https" or not urlsplit(issuer).netloc:
        raise Refusal(f"{where}: issuer {issuer!r} is not an https URL")
    if not isinstance(subject, str) or not subject or subject != subject.strip():
        raise Refusal(f"{where}: subject {subject!r} names no one")
    split = urlsplit(source) if isinstance(source, str) else None
    if (
        split is None
        or split.scheme != "https"
        or not split.netloc
        or split.path.strip("/") == ""
        or split.query
        or split.fragment
        or source != repository(source)
        or source != source.strip()
    ):
        raise Refusal(
            f"{where}: repository {source!r} is not an https repository address as a "
            "certificate names it, with no trailing slash or .git"
        )


def undeclared(plugin: dict, manifest: dict) -> list[str]:
    """Each key `plugin`'s entry or pin names for a service its `manifest` does not declare.

    lemonfiber refuses such an install (`F3-R36`); this says so before a reviewer reads
    the entry, against the manifest at the revision the entry names."""
    services = manifest.get("service", [])
    declared = {one.get("id") for one in services if isinstance(one, dict)} if isinstance(services, list) else set()
    return [
        f"[[plugin.key]] {number} is named for service {one.get(SERVICE)!r}, which the "
        "manifest does not declare"
        for number, one in enumerate(plugin.get("key", []), start=1)
        if one.get(SERVICE) not in declared
    ]


def repository(where: str) -> str:
    """An origin as the repository it names, whatever trailing slash or `.git` it carries."""
    return where.rstrip("/").removesuffix(".git")


def collisions(found: list[dict]) -> list[str]:
    """Two entries that cannot both stand.

    `F5-R12` refuses two plugins of the same name from different origins. One file per
    id settles the names; this is the other direction — one origin registered twice
    under two names, which is the same ambiguity wearing a different hat.
    """
    seen: dict[str, str] = {}
    said: list[str] = []
    for plugin in found:
        at = repository(plugin["origin"])
        if at in seen:
            said.append(f"{at} is registered as both {seen[at]!r} and {plugin['id']!r}")
        seen[at] = plugin["id"]
    return said


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true",
                        help="prove each rule refuses the shape it exists to refuse")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    try:
        found = entries()
    except Refusal as refused:
        print(f"::error::{refused}")
        return 1

    clashing = collisions(found)
    for clash in clashing:
        print(f"::error::{clash}")
    if clashing:
        return 1

    if not found:
        print("No plugins are registered yet.")
        return 0
    for plugin in found:
        print(f"  {plugin['id']:<20} {plugin['origin']} @ {plugin['revision'][:12]}")
    print(f"\n{len(found)} registered, and every entry says what an entry may say.")
    return 0


GOOD = """schema = 1

[plugin]
id       = "komga"
origin   = "https://github.com/lemonfiber-plugins/komga"
revision = "0123456789abcdef0123456789abcdef01234567"
"""

#: A P-256 public key generated for these tests, which signs nothing.
TEST_PEM = """-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEREUov1KyStnZrHvAYlzlljBkh6Nv
iB3WJDheN70fOkMzCbCWA6MXlTcl4DtZTOieeOnJ4zqcOdI8uhfvTE73bQ==
-----END PUBLIC KEY-----"""

#: A public key on another curve, P-384, which lemonfiber checks nothing with.
TEST_P384 = """-----BEGIN PUBLIC KEY-----
MHYwEAYHKoZIzj0CAQYFK4EEACIDYgAE6yBul9XoD0ABnwjkLW/ehrrwOFcepZMf
fOyFKN/px8l2hD133oWJ8O4bFSb2sIy207tAW95Zxr2Klg56jDpezIi/lK4ghC6X
EsT4J3k1qxjWeMbgpPKugn2qE2lI728n
-----END PUBLIC KEY-----"""

#: The good entry, naming one key in each shape.
KEYED = GOOD + f'''
[[plugin.key]]
service = "komga"
pem     = """{TEST_PEM}"""

[[plugin.key]]
service = "komga"
issuer  = "https://token.actions.githubusercontent.com"
subject = "https://github.com/lemonfiber-plugins/komga/.github/workflows/release.yml@refs/heads/main"
repository = "https://github.com/lemonfiber-plugins/komga"
'''

#: The file the good entry is registered in: named for the id it registers.
GOOD_FILE = f"{tomllib.loads(GOOD)['plugin']['id']}.toml"


def key_refusals() -> int:
    """Each key an entry may not name, refused for the reason its refusal says; the
    number that were not."""
    import tempfile

    failures = 0
    unreadable: list[tuple[str, str, str]] = [
        ("a key given as a string refused", GOOD + 'key = "anything"\n',
         "[plugin].key must be [[plugin.key]] tables"),
        ("a key saying both a pem and an identity refused",
         KEYED.replace('[[plugin.key]]\nservice = "komga"\nissuer', "issuer", 1),
         "[[plugin.key]] 1 says issuer, pem, repository, subject"),
        ("a key with an issuer and no subject refused",
         KEYED.replace('subject = "https://github.com/lemonfiber-plugins/komga/.github/workflows/'
                       'release.yml@refs/heads/main"\n', ""),
         "[[plugin.key]] 2 says issuer, repository;"),
        ("a key with an issuer and a subject and no repository refused",
         KEYED.replace('repository = "https://github.com/lemonfiber-plugins/komga"\n', ""),
         "[[plugin.key]] 2 says issuer, subject;"),
        ("a repository that is not https refused",
         KEYED.replace('repository = "https://', 'repository = "http://'),
         "[[plugin.key]] 2: repository 'http://github.com/lemonfiber-plugins/komga' is not"),
        ("a repository written with .git refused",
         KEYED.replace('plugins/komga"\n', 'plugins/komga.git"\n'),
         "[[plugin.key]] 2: repository 'https://github.com/lemonfiber-plugins/komga.git' is not"),
        ("a repository naming only a host refused",
         KEYED.replace('repository = "https://github.com/lemonfiber-plugins/komga"', 'repository = "https://github.com"'),
         "[[plugin.key]] 2: repository 'https://github.com' is not"),
        ("a key saying nothing lemonfiber reads refused",
         GOOD + '\n[[plugin.key]]\nservice = "komga"\nfingerprint = "abc"\n',
         "[[plugin.key]] 1 says fingerprint;"),
        ("a key naming no service refused", KEYED.replace('service = "komga"\npem', "pem", 1),
         "[[plugin.key]] 1: service None is not the id of a service"),
        ("a key naming a service by no id refused",
         KEYED.replace('service = "komga"\npem', 'service = "Komga"\npem', 1),
         "[[plugin.key]] 1: service 'Komga' is not the id of a service"),
        ("a pem that is no PEM block refused", KEYED.replace("-----BEGIN PUBLIC KEY-----", ""),
         "[[plugin.key]] 1: pem is not a PEM block"),
        ("a pem whose base64 does not decode refused", KEYED.replace("MFkwEwYH", "MFkw!wYH"),
         "[[plugin.key]] 1: pem's base64 does not decode"),
        ("a pem on another curve refused", KEYED.replace(TEST_PEM, TEST_P384),
         "[[plugin.key]] 1: pem is not a public key on the P-256 curve"),
        ("an issuer that is not https refused",
         KEYED.replace('issuer  = "https://', 'issuer  = "ftp://'),
         "[[plugin.key]] 2: issuer 'ftp://token.actions.githubusercontent.com' is not an https URL"),
        ("an empty subject refused",
         KEYED.replace('"https://github.com/lemonfiber-plugins/komga/.github/workflows/release.yml'
                       '@refs/heads/main"', '""'),
         "[[plugin.key]] 2: subject '' names no one"),
    ]
    for what, text, because in unreadable:
        with tempfile.TemporaryDirectory() as box:
            path = pathlib.Path(box) / GOOD_FILE
            path.write_text(text, encoding="utf-8")
            try:
                read(path)
                said = ""
            except Refusal as refused:
                said = str(refused)
        if said.startswith(f"{GOOD_FILE}: {because}"):
            print(f"  ok   {what}")
        else:
            print(f"  FAIL {what}: {said or 'read'}")
            failures += 1

    return failures


def self_test() -> int:
    """Each rule, against the shape it exists to refuse."""
    import tempfile

    read_cases: list[tuple[str, str, str]] = [
        ("a complete entry is read", GOOD_FILE, GOOD),
        ("an entry naming a PEM key and a keyless identity is read", GOOD_FILE, KEYED),
    ]
    cases: list[tuple[str, str, str]] = [
        ("a schema this does not read refused", GOOD_FILE, GOOD.replace("schema = 1", "schema = 2")),
        ("a missing [plugin] refused", GOOD_FILE, "schema = 1\n"),
        ("a missing revision refused", GOOD_FILE,
         GOOD.replace('revision = "0123456789abcdef0123456789abcdef01234567"\n', "")),
        ("a field nothing reads refused", GOOD_FILE, GOOD + 'summary = "no"\n'),
        ("an id that is not one refused", "Komga.toml", GOOD.replace('"komga"', '"Komga"')),
        ("a file named for another plugin refused", "kavita.toml", GOOD),
        ("an ssh origin refused", GOOD_FILE, GOOD.replace("https://github.com/", "ssh://git@github.com/")),
        ("an origin carrying credentials refused", GOOD_FILE,
         GOOD.replace("https://github.com/", "https://token@github.com/")),
        ("an origin naming no repository refused", GOOD_FILE,
         GOOD.replace("https://github.com/lemonfiber-plugins/komga", "https://github.com")),
        ("an origin carrying a fragment refused", GOOD_FILE,
         GOOD.replace("plugins/komga", "plugins/komga#anything")),
        ("a branch where a commit belongs refused", GOOD_FILE,
         GOOD.replace('"0123456789abcdef0123456789abcdef01234567"', '"main"')),
        ("a short commit refused", GOOD_FILE,
         GOOD.replace('"0123456789abcdef0123456789abcdef01234567"', '"0123456"')),
    ]

    failures = 0
    for index, (what, name, text) in enumerate([*read_cases, *cases]):
        with tempfile.TemporaryDirectory() as box:
            path = pathlib.Path(box) / name
            path.write_text(text, encoding="utf-8")
            try:
                read(path)
                refused = False
            except Refusal:
                refused = True
        wanted = index >= len(read_cases)
        if refused == wanted:
            print(f"  ok   {what}")
        else:
            print(f"  FAIL {what}")
            failures += 1

    failures += key_refusals()

    keyed = tomllib.loads(KEYED)["plugin"]
    serving = '[[service]]\nid = "komga"\n'
    for what, manifest, wanted in [
        ("a key named for a service the manifest declares holds", serving, []),
        ("a key named for a service the manifest does not declare refused",
         serving.replace('"komga"', '"kavita"'),
         [f"[[plugin.key]] {number} is named for service 'komga', which the manifest does "
          "not declare" for number in (1, 2)]),
    ]:
        if undeclared(keyed, tomllib.loads(manifest)) == wanted:
            print(f"  ok   {what}")
        else:
            print(f"  FAIL {what}: {undeclared(keyed, tomllib.loads(manifest))}")
            failures += 1

    twice = [
        {"id": "komga", "origin": "https://github.com/lemonfiber-plugins/komga", "revision": "a" * 40},
        {"id": "comics", "origin": "https://github.com/lemonfiber-plugins/komga.git", "revision": "b" * 40},
    ]
    if collisions(twice):
        print("  ok   one origin registered under two names refused")
    else:
        print("  FAIL one origin registered under two names refused")
        failures += 1

    print("\nself-test passed." if not failures else f"\n{failures} rule(s) did not refuse.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
