#!/usr/bin/env python3
"""The keyless identity each image lemonfiber builds is signed as (F5-R17).

The default bundle's pin of a part carries a key for each image the part runs
(`F3-R36`), and for an image lemonfiber builds, under `ghcr.io/lemonfiber/` or
`ghcr.io/lemonfiber-plugins/`, the train writes it: the GitHub Actions issuer, as the
subject the workflow of lemonfiber/spec that published and attested the image, at the
commit the building repository's own workflow calls it at, and as the repository the
building repository, which the image's certificate names as the one the build ran in.
The subject is read from the building repository's tree at the revision the image was
built from, so the pin's review covers it:

- the image names the repository that builds it (REPO-R112): `ghcr.io/lemonfiber/<id>`
  is built by `lemonfiber/lemonfiber-<id>` and `ghcr.io/lemonfiber-plugins/<id>` by
  `lemonfiber-plugins/<id>`, so the plugin `caddy` runs `ghcr.io/lemonfiber/caddy`,
  built by `lemonfiber/lemonfiber-caddy`, beside its adapter
  `ghcr.io/lemonfiber-plugins/caddy`, built by its own origin (OPS-R86, OPS-R93); an
  adapter published before REPO-R112, `ghcr.io/lemonfiber/<id>-adapter`, was built by
  `lemonfiber/plugin-<id>`, the repository its certificate names, and is its pin's own;
- `ghcr.io/lemonfiber-plugins/<id>/<service>`, which a plugin's repository builds of an
  upstream, is built by `lemonfiber-plugins/<id>` (REPO-R112);
- an image tagged `main-<12 hex>` was built from that commit of its repository's
  default branch, one tagged `X.Y.Z` from the commit its tag `vX.Y.Z` names (OPS-R94),
  and one built of an upstream, tagged `<release>-<12 hex>`, from the commit it ends in;
- the tree's workflows call exactly one of lemonfiber/spec's publishing workflows, at a
  full commit, and that call is the subject: `nested-image.yml` for an image built of an
  upstream, and one of the others for any other. None, or two different calls, is refused:
  nothing here picks between them.

The rules a pin's keys are held to are here too, for `bundle.py` to apply: each in a shape
a catalogue entry's key may take, one the train writes for every image lemonfiber builds
that the pin's copy runs, none for a service the copy does not declare, and, held to the
origin, each the train writes equal to the one read again from the tree that built it.

Run:  python3 registry/keyed.py --self-test
Needs: git and the network to fetch each building repository, outside the self-test.
"""

from __future__ import annotations

import argparse
import functools
import pathlib
import re
import sys
import tempfile
from typing import NamedTuple

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import entry as entries_module  # noqa: E402
import parts  # noqa: E402
import tree  # noqa: E402

#: What a bundle pin says its keys under, one table each after the pin.
KEY = "key"

#: The OIDC issuer of every GitHub Actions workflow's keyless certificate.
ISSUER = "https://token.actions.githubusercontent.com"

#: Where a called workflow of lemonfiber/spec is, as a certificate's subject names it.
SPEC_WORKFLOWS = "https://github.com/lemonfiber/spec/.github/workflows/"

#: The workflows of lemonfiber/spec that publish an image and attest it.
PUBLISHING = ("adapter-release.yml", "first-party-image.yml", "rust-service-release.yml")

#: The one that publishes and attests an image a plugin's repository builds of an upstream.
NESTED = ("nested-image.yml",)

WORKFLOWS = pathlib.PurePosixPath(".github/workflows")

#: One job calling a workflow of lemonfiber/spec, at a full commit.
CALLED = re.compile(
    r"^[ \t]*(?:-[ \t]+)?uses:[ \t]*[\"']?lemonfiber/spec/\.github/workflows/"
    r"(?P<file>[A-Za-z0-9._-]+)@(?P<commit>[0-9a-f]{40})(?![0-9A-Za-z])",
    re.MULTILINE,
)

#: A subject the train writes: one publishing workflow of lemonfiber/spec at a full commit.
WRITTEN = re.compile(
    rf"\A{re.escape(SPEC_WORKFLOWS)}(?:{'|'.join(map(re.escape, PUBLISHING + NESTED))})@[0-9a-f]{{40}}\Z"
)

COMMIT_TAG = re.compile(r"\Amain-(?P<prefix>[0-9a-f]{12})\Z")
RELEASE_TAG = re.compile(r"\A\d+\.\d+\.\d+\Z")
#: The tag of an image built of an upstream: the upstream's release, then the commit.
NESTED_TAG = re.compile(r"\A[A-Za-z0-9_][A-Za-z0-9._-]*-(?P<prefix>[0-9a-f]{12})\Z")


class Refusal(Exception):
    """An image whose identity cannot be read, with why."""


def written(subject: object) -> bool:
    """Whether `subject` is one the train writes."""
    return isinstance(subject, str) and WRITTEN.match(subject) is not None


def builder(pin: dict, image: str) -> str:
    """The repository that builds `image`, which `pin`'s plugin runs: the one the image names,
    or the pin's origin where it names none."""
    return parts.origin_building(image) or pin["origin"]


def called(root: pathlib.Path, publishing: tuple[str, ...] = PUBLISHING) -> set[tuple[str, str]]:
    """Each of the `publishing` workflows of lemonfiber/spec the workflows under `root` call, and
    the commit each call names, read through no symbolic link, or a refusal."""
    files, refused = tree.walked(root, WORKFLOWS.as_posix())
    if refused:
        raise Refusal(f"{WORKFLOWS} cannot be read: {'; '.join(refused)}")
    found: set[tuple[str, str]] = set()
    for path in sorted(files):
        if pathlib.PurePosixPath(path).parent != WORKFLOWS or not path.endswith((".yml", ".yaml")):
            continue
        try:
            text = tree.contained(root, path).read_text(encoding="utf-8", errors="replace")
        except (tree.Unreadable, OSError) as unread:
            raise Refusal(f"{path} cannot be read: {unread}") from unread
        found |= {(one["file"], one["commit"]) for one in CALLED.finditer(text)
                  if one["file"] in publishing}
    return found


def subject(calls: set[tuple[str, str]], where: str, publishing: tuple[str, ...] = PUBLISHING) -> str:
    """The subject the one publishing call in `calls` signs as, or a refusal."""
    if len(calls) != 1:
        said = ", ".join(f"{file}@{commit[:12]}" for file, commit in sorted(calls)) or "none"
        raise Refusal(
            f"{where} calls {len(calls)} publishing workflows of lemonfiber/spec ({said}), "
            f"and an image's identity is the one of {', '.join(publishing)} it calls"
        )
    ((file, commit),) = calls
    return f"{SPEC_WORKFLOWS}{file}@{commit}"


def built_from(origin: str, tag: str, into: pathlib.Path, nested: bool = False) -> str:
    """The commit of `origin` an image tagged `tag` was built from, checked out into `into`;
    `nested` where the image is one built of an upstream."""
    named = (NESTED_TAG if nested else COMMIT_TAG).match(tag)
    if named is not None:
        revision = on_default_branch(origin, named["prefix"])
    elif RELEASE_TAG.match(tag) and not nested:
        revision = f"refs/tags/v{tag}"
    else:
        wanted = "<release>-<12 hex>" if nested else "main-<12 hex> nor a release"
        raise Refusal(f"{origin}: tag {tag!r} is {'not' if nested else 'neither'} {wanted}")
    why = check.fetched(origin, revision, into)
    if why is not None:
        raise Refusal(f"{origin} at {revision}: {why}")
    head = check.ran("git", "rev-parse", "HEAD", at=into)
    return head.stdout.strip()


def on_default_branch(origin: str, prefix: str) -> str:
    """The one commit of `origin`'s default branch whose name starts with `prefix`."""
    with tempfile.TemporaryDirectory() as box:
        at = pathlib.Path(box)
        for step in (
            ("git", "init", "--quiet"),
            ("git", "remote", "add", "origin", origin),
            ("git", "-c", "core.hooksPath=/dev/null", "fetch", "--quiet", "--filter=tree:0",
             "--no-tags", "origin", "HEAD"),
        ):
            done = check.ran(*step, at=at)
            if done.returncode != 0:
                said = (done.stderr or done.stdout).strip().splitlines()
                raise Refusal(f"{origin}: its default branch could not be fetched: "
                              f"{said[-1] if said else 'no output'}")
        listed = check.ran("git", "rev-list", "FETCH_HEAD", at=at).stdout.split()
    matching = [commit for commit in listed if commit.startswith(prefix)]
    if len(matching) != 1:
        raise Refusal(f"{origin}: {len(matching)} commits of its default branch start with {prefix}")
    return matching[0]


class Source(NamedTuple):
    """What the tree an image was built from says: the subject the image is signed as, and the
    plugin manifest at the tree's root, empty where the tree holds none."""

    subject: str
    manifest: dict


def manifest_in(root: pathlib.Path, where: str) -> dict:
    """The plugin manifest at `root`, empty where there is none, or a refusal."""
    if not (root / tree.MANIFEST).exists(follow_symlinks=False):
        return {}
    try:
        return tree.manifest_of(root)
    except tree.Unreadable as unread:
        raise Refusal(f"{where}: {'; '.join(unread.problems)}") from unread


@functools.cache
def source_of(origin: str, tag: str, nested: bool = False) -> Source:
    """What the tree of `origin` an image tagged `tag` was built from says, fetched once a run;
    `nested` where the image is one built of an upstream."""
    publishing = NESTED if nested else PUBLISHING
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box) / "source"
        where = f"{origin} at {built_from(origin, tag, root, nested)[:12]}"
        return Source(subject(called(root, publishing), where, publishing), manifest_in(root, where))


def built_source(pin: dict, service: dict) -> Source:
    """What the tree the image `service` of `pin`'s plugin runs was built from says."""
    return source_of(builder(pin, service["image"]), str(service.get("tag")), parts.nested(service["image"]))


def owned(manifest: dict) -> list[dict]:
    """Each service of `manifest` running an image lemonfiber builds."""
    return parts.built_of(parts.services_of(manifest))


def keys_of(pin: dict, manifest: dict) -> list[dict]:
    """The key of each image lemonfiber builds that `pin`'s manifest runs, each named for
    its service, ordered by service."""
    keys = [{"service": service["id"], "issuer": ISSUER, "subject": built_source(pin, service).subject,
             "repository": builder(pin, service["image"])} for service in owned(manifest)]
    return sorted(keys, key=lambda one: one["service"])


def rendered(name: str, keys: list[dict], quoted) -> list[str]:
    """Each key a pin of the table `name` carries, as its own table after the pin, fields
    aligned, each value written by `quoted`."""
    lines = []
    for one in keys:
        width = max(len(field) for field in one)
        lines += ["", f"[[{name}.{KEY}]]", *(f"{field:<{width}} = {quoted(one[field])}" for field in one)]
    return lines


def shape_problems(pin: dict, where: str) -> list[str]:
    """Each key a pin carries, in a shape lemonfiber reads, as a catalogue entry's is (F5-R16)."""
    try:
        entries_module.keys(pin.get(KEY, []), where)
    except entries_module.Refusal as refused:
        return [str(refused)]
    return []


def unkeyed_problems(pin: dict, manifest: dict) -> list[str]:
    """Each image lemonfiber builds that the manifest runs and the pin carries no key the train
    writes for, and each key named for a service the manifest does not declare (F5-R17)."""
    keys = pin.get(KEY, [])
    said = entries_module.undeclared(pin, manifest)
    for service in owned(manifest):
        found = [one for one in keys if one.get("service") == service.get("id")
                 and one.get("issuer") == ISSUER and written(one.get("subject"))
                 and one.get("repository") == builder(pin, str(service.get("image")))]
        if len(found) != 1:
            said.append(
                f"service {service.get('id')} runs {service.get('image')}, and the pin carries "
                f"{len(found)} keys the train writes for it, not one"
            )
    return said


def moved(pin: dict, manifest: dict) -> list[dict]:
    """The keys a pin moved to `manifest` carries: the one the train writes for each image
    lemonfiber builds, and those a person's pull request named for the others."""
    ours = {service.get("id") for service in owned(manifest)}
    named = [one for one in pin.get(KEY, []) if one.get("service") not in ours]
    return sorted([*keys_of(pin, manifest), *named], key=lambda one: one["service"])


def reread_problems(pin: dict, manifest: dict) -> list[str]:
    """Each key the train writes that the pin carries other than the one read from the tree
    that built the image (F5-R17)."""
    ours = {service.get("id") for service in owned(manifest)}
    carried = [one for one in pin.get(KEY, []) if one.get("service") in ours]
    read = keys_of(pin, manifest)
    if carried == read:
        return []
    return [f"the pin's key for service {one['service']} is not {one['subject']}, the identity read from "
            "the tree that built its image" for one in read if one not in carried] or [
            "the pin carries a key for an image lemonfiber builds that the train does not write"]


def cases() -> list[tuple[str, bool, bool]]:
    """Each rule that needs no network, against the case it exists for: what, whether it
    should hold, and whether it did."""
    found: list[tuple[str, bool, bool]] = []

    def said(what: str, held: bool) -> None:
        found.append((what, True, held))

    pin = {"id": "dashy", "origin": "https://github.com/lemonfiber-plugins/dashy"}
    legacy = "ghcr.io/lemonfiber/dashy-adapter"
    said("ghcr.io/lemonfiber/<id> is built by lemonfiber/lemonfiber-<id>",
         builder(pin, "ghcr.io/lemonfiber/dashy") == "https://github.com/lemonfiber/lemonfiber-dashy")
    said("ghcr.io/lemonfiber-plugins/<id> is built by lemonfiber-plugins/<id>",
         builder(pin, "ghcr.io/lemonfiber-plugins/dashy") == pin["origin"])
    said("an adapter published before REPO-R112 is built by lemonfiber/plugin-<id>, as its certificate says",
         builder(pin, f"{legacy}:0.19.2") == "https://github.com/lemonfiber/plugin-dashy")
    said("a pin in lemonfiber-plugins publishes the adapter its repository built before it moved",
         parts.published_of(pin, [{"image": legacy}, {"image": "ghcr.io/lemonfiber/dashy"}]) == [{"image": legacy}])
    said("a pin elsewhere publishes no adapter of lemonfiber/plugin-<id>",
         parts.published_of({"id": "dashy", "origin": "https://github.com/someone/dashy"},
                            [{"image": legacy}]) == [])
    said("ghcr.io/lemonfiber/lemonfiber is built by lemonfiber/lemonfiber",
         builder(pin, "ghcr.io/lemonfiber/lemonfiber") == "https://github.com/lemonfiber/lemonfiber")
    clash = [(f"ghcr.io/{owner}/{name}", f"https://github.com/{owner}/{repository}")
             for name in ("caddy", "dashy", "medusa", "door")
             for owner, repository in (("lemonfiber", f"lemonfiber-{name}"), ("lemonfiber-plugins", name))]
    elsewhere = {"id": "dashy", "origin": "https://github.com/someone/else"}
    said("a rebuilt upstream and the adapter of one id are built by two repositories, whatever the origin",
         all(builder(elsewhere, image) == origin for image, origin in clash))
    said("each repository of a clashing id builds the image named for it",
         all(parts.image_built_by(origin) == image for image, origin in clash))
    said("an image is read by its name, its tag and digest aside",
         builder(pin, f"ghcr.io/lemonfiber-plugins/door:0.19.0@sha256:{'a' * 64}")
         == "https://github.com/lemonfiber-plugins/door")
    said("an image neither organisation builds is an upstream's, and the plugin's origin answers for it",
         [parts.origin_building(image) for image in (
             "docker.io/library/caddy", "ghcr.io/else/caddy", "ghcr.io/lemonfiber/x/y",
             "ghcr.io/lemonfiber-plugins/x/y/z", "ghcr.io/lemonfiber-plugins/x/Y",
             "ghcr.io/lemonfiber-pluginsx/caddy", "registry.example/lemonfiber/caddy")] == [None] * 7
         and builder(pin, "docker.io/library/caddy") == pin["origin"])
    rebuilt = f"ghcr.io/lemonfiber-plugins/dashy/dashy:4.7.0-{'a' * 12}"
    said("an image a plugin's repository builds of an upstream is built by that repository",
         builder(pin, rebuilt) == pin["origin"] and parts.nested(rebuilt))
    said("an image named after its repository is not one built of an upstream",
         not any(parts.nested(image) for image in ("ghcr.io/lemonfiber-plugins/dashy", "ghcr.io/lemonfiber/dashy")))
    said("an image built of an upstream is not one its repository publishes at its release",
         parts.published_of(pin, [{"image": rebuilt}, {"image": "ghcr.io/lemonfiber-plugins/dashy"}])
         == [{"image": "ghcr.io/lemonfiber-plugins/dashy"}])
    said("the tag of an image built of an upstream ends in its commit",
         [ends["prefix"] if (ends := NESTED_TAG.match(tag)) else None for tag in (
             f"v1.6.3-ls378-{'b' * 12}", f"4.7.0-{'c' * 12}", "4.7.0", "b" * 12)]
         == ["b" * 12, "c" * 12, None, None])
    said("a repository building no image by the rule builds none",
         [parts.image_built_by(origin) for origin in (
             "https://github.com/lemonfiber/spec", "https://github.com/else/caddy",
             "https://gitlab.com/lemonfiber-plugins/caddy",
             "https://github.com/lemonfiber-plugins/caddy.git")] == [None] * 4)
    own = {"id": "decline", "origin": "https://github.com/lemonfiber/lemonfiber-decline"}
    said("a plugin whose origin is lemonfiber/lemonfiber-<id> builds its own image",
         builder(own, "ghcr.io/lemonfiber/decline") == own["origin"])

    commit, other, release_file = "1a009421a95d757a2583c613205f34c4e7aaa803", "f" * 40, "release.yml"
    release = (
        "jobs:\n  release:\n    permissions:\n      attestations: write\n"
        f"    uses: lemonfiber/spec/.github/workflows/adapter-release.yml@{commit} # v1.0.179\n"
    )
    gates = f"jobs:\n  gates:\n    uses: lemonfiber/spec/.github/workflows/gates.yml@{other}\n"
    cases = [
        ("the one publishing call is the subject", {release_file: release, "gates.yml": gates},
         f"{SPEC_WORKFLOWS}adapter-release.yml@{commit}"),
        ("a tree calling no publishing workflow is refused", {"gates.yml": gates}, None),
        ("a tree calling two different publishing workflows is refused",
         {release_file: release,
          "image.yml": release.replace("adapter-release", "first-party-image")}, None),
        ("a call by a branch rather than a commit is not read as one",
         {release_file: release.replace(commit, "main")}, None),
        ("the same call in two workflows is one call",
         {release_file: release, "again.yaml": release},
         f"{SPEC_WORKFLOWS}adapter-release.yml@{commit}"),
    ]
    for what, workflows, wanted in cases:
        with tempfile.TemporaryDirectory() as box:
            root = pathlib.Path(box)
            (root / WORKFLOWS).mkdir(parents=True)
            for name, text in workflows.items():
                (root / WORKFLOWS / name).write_text(text, encoding="utf-8")
            try:
                got = subject(called(root), "the tree")
            except Refusal:
                got = None
        said(what, got == wanted)

    both = {release_file: release, "nested.yml": release.replace("adapter-release", "nested-image")}
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        (root / WORKFLOWS).mkdir(parents=True)
        for name, text in both.items():
            (root / WORKFLOWS / name).write_text(text, encoding="utf-8")
        said("each image of a tree that publishes both kinds is signed as its own workflow",
             [subject(called(root, kind), "the tree", kind) for kind in (PUBLISHING, NESTED)]
             == [f"{SPEC_WORKFLOWS}{file}@{commit}" for file in ("adapter-release.yml", *NESTED)])

    said("a subject the train writes is read as one",
         all(written(f"{SPEC_WORKFLOWS}{file}@{commit}") for file in PUBLISHING + NESTED))
    said("a subject naming another workflow, a branch or another repository is not",
         not any(written(one) for one in (
             f"{SPEC_WORKFLOWS}gates.yml@{commit}",
             f"{SPEC_WORKFLOWS}adapter-release.yml@main",
             f"https://github.com/else/spec/.github/workflows/adapter-release.yml@{commit}",
         )))

    with tempfile.TemporaryDirectory() as box:
        root, elsewhere = pathlib.Path(box) / "tree", pathlib.Path(box) / "elsewhere"
        (root / WORKFLOWS).mkdir(parents=True)
        elsewhere.mkdir()
        (elsewhere / release_file).write_text(release, encoding="utf-8")
        (root / WORKFLOWS / release_file).symlink_to(elsewhere / release_file)
        try:
            called(root)
            said("a workflow reached through a symbolic link is refused", False)
        except Refusal:
            said("a workflow reached through a symbolic link is refused", True)
        (root / WORKFLOWS / release_file).unlink()
        (root / WORKFLOWS).rmdir()
        (root / WORKFLOWS).symlink_to(elsewhere, target_is_directory=True)
        try:
            called(root)
            said("a workflows directory reached through a symbolic link is refused", False)
        except Refusal:
            said("a workflows directory reached through a symbolic link is refused", True)
        nested = pathlib.Path(box) / "nested"
        (nested / WORKFLOWS / "deeper").mkdir(parents=True)
        (nested / WORKFLOWS / "deeper" / release_file).write_text(release, encoding="utf-8")
        said("a workflow below the workflows directory is not one GitHub runs",
             called(nested) == set())

    try:
        built_from("https://github.com/lemonfiber-plugins/dashy", "latest", pathlib.Path("unused"))
        said("a tag that names no revision is refused", False)
    except Refusal:
        said("a tag that names no revision is refused", True)
    try:
        built_from("https://github.com/lemonfiber-plugins/dashy", "4.7.0", pathlib.Path("unused"), nested=True)
        said("an image built of an upstream whose tag names no commit is refused", False)
    except Refusal:
        said("an image built of an upstream whose tag names no commit is refused", True)
    return found


def self_test() -> int:
    """Each rule that needs no network, against the case it exists for."""
    failures = 0
    for what, expected, got in cases():
        print(f"  {'ok  ' if expected == got else 'FAIL'} {what}")
        failures += expected != got
    print("\nself-test passed." if not failures else f"\n{failures} rule(s) did not hold.")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="prove each rule, with no network")
    parser.add_argument("--origin", help="the repository that built the image")
    parser.add_argument("--tag", help="the tag the image is pinned at")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.origin or not args.tag:
        parser.error("--origin and --tag, or --self-test")
    try:
        print(source_of(args.origin, args.tag).subject)
    except Refusal as refused:
        print(f"::error::{refused}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
