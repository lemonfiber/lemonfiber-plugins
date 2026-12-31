"""An adapter built for another upstream image than its manifest names is refused, by the
`bundle` check and by the train's move, as `bundle.py --self-test` holds it (F14-R13)."""

from __future__ import annotations

import contextlib
import pathlib
import tempfile
from collections.abc import Iterator

import check
import fronted
import keyed
import test_keyed

import bundle

Case = tuple[str, bool, bool]

#: The reader of a building tree itself, which `test_bundle.self_test` replaces.
SOURCE_OF = keyed.source_of

BUILT_FOR = "sha256:" + "06" * 32
REBUILT = "sha256:" + "1b" * 32

PUBLISHING = f"adapter-release.yml@{'5e' * 20}"
WORKFLOW = f"jobs:\n  release:\n    uses: lemonfiber/spec/.github/workflows/{PUBLISHING}\n".encode()
WORKFLOW_SUBJECT = f"{keyed.SPEC_WORKFLOWS}{PUBLISHING}"


@contextlib.contextmanager
def reading(source) -> Iterator[None]:
    """Each building tree read by `source`."""
    kept, keyed.source_of = keyed.source_of, source
    try:
        yield
    finally:
        keyed.source_of = kept


def naming(digest: str, tag: str = "0.18.0") -> bytes:
    """Jellyfin's manifest pinning its upstream at `digest` and its adapter at `tag`."""
    import test_bundle

    return (test_bundle.TREES["jellyfin"]["plugin.toml"]
            .replace(b'tag = "10.10.7"\n', f'tag = "10.10.7"\ndigest = "{digest}"\n'.encode())
            .replace(b'tag = "0.18.0"', f'tag = "{tag}"'.encode()))


def cases() -> list[Case]:
    """The rule against a building tree handed to it, then against one fetched by its tag."""
    import test_bundle

    pin = test_bundle.PINS["jellyfin"]
    manifest = bundle.parsed(naming(BUILT_FOR))

    def said(built: dict, asked: dict = manifest) -> list[str]:
        with reading(lambda origin, tag, nested=False: keyed.Source("", built)):
            return fronted.problems(pin, asked)

    rebuilt = said(bundle.parsed(naming(REBUILT)))
    unfronted = bundle.parsed(naming(BUILT_FOR).replace(b'fronts = "jellyfin"\n', b""))
    found = [
        ("an adapter built for the image its manifest names holds", True, said(manifest) == []),
        ("an adapter built for another image than its manifest names refused, naming both", True,
         len(rebuilt) == 1 and BUILT_FOR in rebuilt[0] and REBUILT in rebuilt[0]),
        ("an adapter whose tree names no image for what it fronts refused", True, len(said({})) == 1),
        ("a service fronting nothing is held to no upstream", True, said({}, unfronted) == []),
    ]

    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        named = {**test_bundle.TREES["jellyfin"], "plugin.toml": naming(BUILT_FOR)}
        test_bundle.laid(root / "held", {"jellyfin": named})
        held = root / "held" / "jellyfin"
        read = bundle.read(test_bundle.stack_of(test_bundle.PINS))
        revision = test_bundle.committed(root / "revision", named)
        asked = {"same": bundle.parsed(naming(BUILT_FOR)), "another": bundle.parsed(naming(REBUILT))}
        moves, holds = {}, {}
        kept, check.holds = check.holds, lambda source, carried=None: (True, [])
        try:
            for which, built in asked.items():
                with reading(lambda origin, tag, nested=False, built=built: keyed.Source(test_keyed.SUBJECT, built)):
                    moves[which] = test_bundle.refuses(
                        lambda: bundle.moved_tree(pin, "f" * 40, held, read))
                    with test_bundle.served(root / "revision", pin["origin"]):
                        holds[which] = bundle.held_to_origin({**pin, "revision": revision}, held)
        finally:
            check.holds = kept

        building = root / "building"
        tag = f"main-{test_bundle.committed(building, {**named, '.github/workflows/release.yml': WORKFLOW})[:12]}"
        with test_bundle.served(building, pin["origin"]), reading(SOURCE_OF):
            fetched = [fronted.problems(pin, bundle.parsed(naming(digest, tag))) for digest in (BUILT_FOR, REBUILT)]
            subject = keyed.source_of(pin["origin"], tag).subject
        at = building / "plugin.toml"
        at.write_text("id = \n", encoding="utf-8")
        unreadable = test_bundle.refuses(lambda: keyed.manifest_in(building, "the tree"), keyed.Refusal)
        at.unlink()
        bare = keyed.manifest_in(building, "the tree")
        at.symlink_to(held / "plugin.toml")
        linked = test_bundle.refuses(lambda: keyed.manifest_in(building, "the tree"), keyed.Refusal)
    return [
        *found,
        ("the train moves a pin to a revision whose adapter was built for its image", False, moves["same"]),
        ("the train does not move a pin to a revision whose adapter was built for another image", True,
         moves["another"]),
        ("a pin whose adapter was built for its manifest's image holds", True, holds["same"][0]),
        ("a pin whose adapter was built for another image does not hold", True,
         holds["another"][0] is False and any(REBUILT in line for line in holds["another"][1])),
        ("the tree a main-<12 hex> image was built from is read for the image its adapter was built for",
         True, fetched[0] == [] and len(fetched[1]) == 1 and BUILT_FOR in fetched[1][0]),
        ("the subject is read from that same tree", True, subject == WORKFLOW_SUBJECT),
        ("a building tree whose manifest is not TOML refused", True, unreadable),
        ("a building tree whose manifest is a symbolic link refused", True, linked),
        ("a building tree holding no manifest names nothing", True, bare == {}),
    ]
