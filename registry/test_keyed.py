"""The keys a bundle pin carries, as `bundle.py --self-test` holds them (F5-R16, F5-R17).

Read against `test_bundle`'s trees and pins, with every identity the one its self-test
reads every image lemonfiber builds as signed by."""

from __future__ import annotations

import pathlib
import tempfile

import keyed

import bundle

Case = tuple[str, bool, bool]

#: The identity every image lemonfiber builds is read as signed by in the self-test, which
#: fetches no tree.
SUBJECT = f"{keyed.SPEC_WORKFLOWS}adapter-release.yml@5e3ef10f7037f6a53d5bfd2cf87ed1c69cbc4387"


def keys_for(pin: dict, files: dict[str, bytes]) -> list[dict]:
    """The key the train writes for each image lemonfiber builds that `pin`'s tree runs."""
    return [{"service": service["id"], "issuer": keyed.ISSUER, "subject": SUBJECT,
             "repository": keyed.builder(pin, service["image"])}
            for service in sorted(keyed.owned(bundle.parsed(files["plugin.toml"])), key=lambda one: one["id"])]


def cases() -> list[Case]:
    """The keys a pin carries (F5-R17): written as tables of their own, read in a shape
    lemonfiber reads, one the train writes for each image lemonfiber builds, and moved with
    the tree that built it."""
    import test_bundle

    jellyfin = test_bundle.PINS["jellyfin"]
    manifest = bundle.parsed(test_bundle.TREES["jellyfin"]["plugin.toml"])
    upstream = {"service": "jellyfin", "issuer": keyed.ISSUER,
                "subject": "https://github.com/jellyfin/jellyfin/.github/workflows/release.yml@refs/tags/v10.10.7",
                "repository": "https://github.com/jellyfin/jellyfin"}

    def with_keys(keys: list[dict]) -> str:
        return test_bundle.stack_of({**test_bundle.PINS, "jellyfin": {**jellyfin, "key": keys}})

    trained = jellyfin["key"]
    other = [{**trained[0], "subject": f"{keyed.SPEC_WORKFLOWS}gates.yml@{test_bundle.A_COMMIT}"}]
    elsewhere = [{**trained[0], "repository": "https://github.com/someone/else"}]
    with tempfile.TemporaryDirectory() as box:
        source = pathlib.Path(box)
        test_bundle.laid(source, {"jellyfin": test_bundle.TREES["jellyfin"]})
        read = bundle.read(test_bundle.stack_of(test_bundle.PINS))
        moved, _ = bundle.moved_tree({**jellyfin, "key": [upstream]}, "f" * 40, source / "jellyfin", read)
    clashing, clashing_trees = test_bundle.upstream_built(True)
    caddy = next(pin for pin in bundle.read(clashing).pins if pin["id"] == "caddy")
    caddy_manifest = bundle.parsed(clashing_trees["caddy"]["plugin.toml"])
    building = {"caddy": "https://github.com/lemonfiber/lemonfiber-caddy",
                "caddy-adapter": "https://github.com/lemonfiber-plugins/caddy"}
    swap = {"caddy": "caddy-adapter", "caddy-adapter": "caddy"}
    swapped = [{**one, "repository": building[swap[one["service"]]]} for one in caddy["key"]]
    return [
        ("a pin's keys are written as its own tables after it", True,
         '[[plugin.key]]\nservice    = "jellyfin-adapter"' in test_bundle.stack_of(test_bundle.PINS)),
        ("a pin's keys are read back as written", True,
         next(pin for pin in bundle.read(test_bundle.stack_of(test_bundle.PINS)).pins if pin["id"] == "jellyfin")["key"] == trained),
        ("a pin carrying the key of each image lemonfiber builds holds", True, test_bundle.offline(test_bundle.stack_of(test_bundle.PINS)) == []),
        ("a pin without the key of an image lemonfiber builds refused", True,
         any("carries 0 keys the train writes" in line for line in test_bundle.offline(with_keys([])))),
        ("a key whose subject is no publishing workflow of lemonfiber/spec refused", True,
         any("carries 0 keys the train writes" in line for line in test_bundle.offline(with_keys(other)))),
        ("a key whose repository is not the one that builds the image refused", True,
         any("carries 0 keys the train writes" in line for line in test_bundle.offline(with_keys(elsewhere)))),
        ("a pin whose key names another repository than the one read refused", True,
         keyed.reread_problems({**jellyfin, "key": elsewhere}, manifest) != []),
        ("a key the train writes names the repository that builds the image", True,
         all(one["repository"] == keyed.builder(jellyfin, "ghcr.io/lemonfiber-plugins/jellyfin") for one in trained)),
        ("a rebuilt upstream and the adapter of one id each carry the key of the repository that builds it",
         True, {one["service"]: one["repository"] for one in caddy["key"]} == building),
        ("a rebuilt upstream's key naming its adapter's repository, and the other way round, refused", True,
         sum("carries 0 keys the train writes" in line
             for line in keyed.unkeyed_problems({**caddy, "key": swapped}, caddy_manifest)) == len(building)),
        ("a key for a service the manifest does not declare refused", True,
         any("service 'kavita'" in line for line in test_bundle.offline(with_keys([*trained, {**upstream, "service": "kavita"}])))),
        ("a key in no shape lemonfiber reads refused", True,
         any("[[plugin.key]] 1" in line for line in test_bundle.offline(with_keys([{"service": "jellyfin", "pem": "x"}])))),
        ("a move writes the key of each image lemonfiber builds and keeps those a person named", True,
         moved["key"] == [upstream, *trained]),
        ("a pin whose keys are the ones read from the trees that built its images holds", True,
         keyed.reread_problems(jellyfin, manifest) == []),
        ("a pin whose key is not the one read from the tree that built its image refused", True,
         keyed.reread_problems({**jellyfin, "key": other}, manifest) != []),
    ]
