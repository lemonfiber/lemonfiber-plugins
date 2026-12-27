#!/usr/bin/env python3
"""Hold every registered plugin, and the template they all start from, to what it declares.

`REPO-R61`: fetch the registered revision and, out of the data in that revision alone,
validate the manifest against the schema lemonfiber publishes, run every declared proof
against that plugin's own recordings, and check its declared reach statically. A
registration failing any of it is refused here rather than in review.

The first half of that is `F3-R9`, and it is named here because nothing else names it:
*the manifest schema must be validated in the catalogue's CI so malformed contributions
are caught before merge*. This program is where that happens and `registry.yml` is what
runs it on every pull request, so a malformed manifest is refused before a reviewer sees
it rather than after.

Every verdict is lemonfiber's own. `.github/reader/reader.py`, the template's harness
byte for byte, fetches the release this catalogue's `targets.toml` names, or builds the
commit of lemonfiber's `main` it names while no release reads what the bundled plugins
declare (`REPO-R56`), and asks it `lemonfiber plugin claims`: the schema, the capability
vocabulary and the extension points that build publishes, the rules that read a manifest
whole — a probe left unbound, a recording not in the revision, a recipe reaching an address or carrying a
value no pair permits — and every probe, proof and contributed check against its
recording. Nothing here describes the format (`F10-R2`).

**Nothing from a registered repository is executed** (`REPO-R62`). Four paths are copied
out of the fetched tree and the rest of it is left where it lies: the manifest, the
recordings, the release the author says they proved against, and nothing else. The
programs that then read them are this catalogue's own copies, which is the same line
`F3-R6` draws on an operator's machine — a catalogue that ran a stranger's script in
order to decide whether the stranger's data was acceptable would be answering the
question by doing the thing the question is about.

The proofs run against recordings rather than against a live service (`F10-R4`), and are
reported as what they are (`F10-R6`): a claim about what this plugin declares, which is
weaker than a claim about a service that answered.

A registration is refused where any of its proofs is neither passed nor failing as
declared (`F5-R13`). One failing as declared fails on a recording its manifest says it
fails on, on the constraint it names, and the release is what says so. It does not
refuse the registration, and it is not a pass: each is named under the plugin, with the
recording, the constraint, what the answer held there and the reason.

`--template` asks the same of the template an author starts from (`F10-R7`). It is not
registered and must not be — the README says why — but *does it still validate and prove
unmodified against the commands this catalogue runs* is a question about the format
rather than about one plugin, and it has to be asked somewhere. While this catalogue's
`targets.toml` names a commit, the template is asked of the lemonfiber its own
`targets.toml` names, because it is what a third-party author copies (`REPO-R56`).

Run:  python3 registry/check.py
      python3 registry/check.py --only komga
      python3 registry/check.py --template
Needs: git, the network to fetch the release and the registered revisions, and cargo
where `targets.toml` names a commit.
Exit 0 = every subject holds, 1 = one does not, 2 = this could not be asked.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import entry as entries_module  # noqa: E402
import tree  # noqa: E402

# What is copied out of a fetched revision. Data, and the whole of the data — a plugin
# is `plugin.toml` and its recordings, and `targets.toml` is the author's claim about
# which release they proved against.
TARGETS = "targets.toml"
CARRIED = (tree.MANIFEST, TARGETS)
CARRIED_DIRS = ("fixtures",)

# Where the author's `targets.toml` is kept beside the catalogue's own.
THEIRS = "targets.theirs.toml"

# The lemonfiber this catalogue targets (`REPO-R56`).
OURS = ROOT / TARGETS

HARNESS = ROOT / ".github" / "reader"
sys.path.insert(0, str(HARNESS))
import reader  # noqa: E402

# The template an author starts from. Not an entry and never one: it is the thing
# somebody copies rather than a thing an operator installs, and the README says why
# that distinction is worth keeping. `main` rather than a commit is the other half of
# it — a registration is a revision somebody reviewed, and this is whatever an author
# would copy today.
#
# It is asked here because nothing else asks it. The two gates either side each answer
# about a *change*: the byte-diff in `registry.yml` fails when this repository's harness
# and the template's differ, and the template's own CI fails when a commit there breaks
# it. Neither fires when the template stops holding for a reason that is a commit in
# neither repository — this catalogue moving to a release that reads it differently.
TEMPLATE = {
    "id": "template",
    "origin": "https://github.com/lemonfiber-plugins/template",
    "revision": "main",
}

# What failing these checks means, which is not the same thing for the two subjects. A
# registration this catalogue cannot stand behind is one plugin's problem; a template
# that no longer holds is every author's, because it is what they all start from.
UNHELD_REGISTRATION = "is not a registration this catalogue can stand behind"
UNHELD_TEMPLATE = (
    "no longer validates and proves unmodified against the commands this catalogue "
    "runs, and it is what every author starts from"
)


def ran(*argv: str, at: pathlib.Path | None = None) -> subprocess.CompletedProcess:
    """One command, with its output kept rather than streamed."""
    return subprocess.run(
        argv, cwd=at, capture_output=True, text=True, check=False, timeout=600
    )


def fetched(origin: str, revision: str, into: pathlib.Path) -> str | None:
    """The registered revision, as a tree on disk, or why not.

    A shallow fetch of the one commit. Nothing is checked out that is not in it, and no
    hook of the registered repository runs: `--no-tags`, no submodule recursion, and the
    clone is never asked to do anything but hold bytes.
    """
    into.mkdir(parents=True, exist_ok=True)
    steps = (
        ("git", "init", "--quiet"),
        ("git", "remote", "add", "origin", origin),
        ("git", "-c", "core.hooksPath=/dev/null", "fetch", "--quiet", "--depth", "1",
         "--no-tags", "origin", revision),
        ("git", "-c", "core.hooksPath=/dev/null", "checkout", "--quiet", "FETCH_HEAD"),
    )
    for step in steps:
        done = ran(*step, at=into)
        if done.returncode != 0:
            said = (done.stderr or done.stdout).strip().splitlines()
            return f"{' '.join(step[-3:])} failed: {said[-1] if said else 'no output'}"
    return None


def target_of(targets: pathlib.Path) -> reader.Target | None:
    """The release or commit a `targets.toml` names, or nothing where it names neither."""
    kept = reader.TARGETS
    reader.TARGETS = targets
    try:
        return reader.targeted()
    except (reader.Unasked, OSError, tomllib.TOMLDecodeError):
        return None
    finally:
        reader.TARGETS = kept


def schema_asked(manifest: pathlib.Path, theirs: pathlib.Path, asked: pathlib.Path) -> None:
    """The manifest's schema line, where it names the schema of the author's own
    `targets.toml`, made to name the schema of the lemonfiber it is asked under.

    The line is held to the author's `targets.toml` (`F10-R17`), and a plugin proved
    against another lemonfiber than these checks run is not at fault for it (`OPS-R89`).
    A line naming anything else is left as it is, for the reader to refuse.
    """
    own, ours = target_of(theirs), target_of(asked)
    lines = manifest.read_text(encoding="utf-8").split("\n", 1)
    if own is None or ours is None or lines[0].strip() != f"{reader.DIRECTIVE}{reader.schema_for(own)}":
        return
    manifest.write_text("\n".join([f"{reader.DIRECTIVE}{reader.schema_for(ours)}", *lines[1:]]), encoding="utf-8")


def assembled(
    source: pathlib.Path, into: pathlib.Path, carried: list[str] | None = None, targets: pathlib.Path = OURS
) -> str | None:
    """This catalogue's programs, and that plugin's data, in one tree.

    The direction is the point. The harness, the lemonfiber it fetched or built and the
    `targets.toml` it is asked under are copied *in* from here; the manifest, the recordings
    and the author's own `targets.toml` are copied *in* from there, the last under another
    name so that the lemonfiber asked is the one `targets` names; nothing crosses the other
    way and nothing executable crosses from there at all.

    `carried` names the files of a bundled plugin's tree to copy in place of `fixtures/`:
    its starting files, the recordings its manifest names and its conformance. Either way
    each stand-in the manifest names comes with them, from `source`. `targets`
    is the `targets.toml` the reader is asked under: this catalogue's, or the template's
    own where `asked_under_its_own` says so.
    """
    shutil.copytree(HARNESS, into / ".github" / "reader")
    shutil.copytree(reader.CACHE, into / reader.CACHE.name)
    shutil.copy2(targets, into / TARGETS)
    for name in CARRIED:
        if not tree.held_file(source, name):
            return f"the revision read has no {name} at its root"
        shutil.copy2(tree.contained(source, name), into / (THEIRS if name == TARGETS else name))
    schema_asked(into / tree.MANIFEST, into / THEIRS, targets)
    if carried is not None:
        for path in carried:
            (into / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tree.contained(source, path), into / path)
        standing_in(source, into)
        return None
    for name in CARRIED_DIRS:
        _, refused = tree.walked(source, name)
        if refused:
            return f"the revision read cannot carry {name}/: {'; '.join(refused)}"
        found = tree.contained(source, name)
        if not found.is_dir():
            return f"the revision read has no {name}/ at its root"
        shutil.copytree(found, into / name)
    standing_in(source, into)
    return None


def standing_in(source: pathlib.Path, into: pathlib.Path) -> None:
    """Each stand-in the manifest at `source` names, copied beneath `into`, where lemonfiber
    reads it to judge the manifest (ARCH-R950).

    A bundled copy holds none, since a stand-in is for a recording alone and no part of a
    plugin's tree (ARCH-R267), so each is read from the origin. One is copied only as a new
    `.json` file outside every hidden folder, so none takes the place of a file already here
    or sits beside the reader; any other is left out, for lemonfiber to refuse.
    """
    try:
        named = tree.stand_ins(tree.manifest_of(source))
    except tree.Unreadable:
        return
    for path in named:
        at = into / path
        if (
            tree.held_file(source, path)
            and path.endswith(".json")
            and not any(part.startswith(".") for part in path.split("/"))
            and not at.exists()
        ):
            at.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tree.contained(source, path), at)


class Unaskable(Exception):
    """Something this run needed was not there, which is not a fault in a plugin."""


def target() -> reader.Target:
    """The release, or the full commit of lemonfiber's `main`, this catalogue's `targets.toml`
    names (`REPO-R56`), or why it names neither."""
    try:
        return reader.targeted()
    except (reader.Unasked, OSError, tomllib.TOMLDecodeError) as unnamed:
        raise Unaskable(f"this catalogue's targets.toml names no lemonfiber to ask: {unnamed}") from unnamed


def asked_under_its_own(template: bool) -> bool:
    """Whether the template is asked under its own `targets.toml` rather than this catalogue's.

    It is while this catalogue targets a commit of lemonfiber's `main`, which it names only
    because no release reads what the bundled plugins declare (`REPO-R56`); the template
    is what a third-party author copies, and is held to the lemonfiber it names itself.
    """
    return template and target().commit


def fetched_for(targets: pathlib.Path) -> str | None:
    """The lemonfiber `targets` names, fetched or built into `.lemonfiber/`, or why not."""
    kept = reader.TARGETS
    reader.TARGETS = targets
    try:
        reader.binary()
    except (reader.Unasked, OSError, tomllib.TOMLDecodeError) as absent:
        return f"the lemonfiber its targets.toml names could not be fetched or built: {absent}"
    finally:
        reader.TARGETS = kept
    return None


def described(named: reader.Target) -> str:
    """The lemonfiber a target names, as a run reports it."""
    return str(named) if named.commit else f"lemonfiber {named.name}"


def a_reader_is_here() -> str:
    """The lemonfiber this catalogue targets, fetched and verified or built, before anything
    is judged, and how it is reported.

    Raised rather than returned: a registration nothing could ask about is unproven, and
    reporting no faults would read as clear. A release is fetched and held to its
    published digest; a commit is held to lemonfiber's `main` and built from source, once,
    into `.lemonfiber/`.
    """
    named = target()
    try:
        reader.binary()
    except (reader.Unasked, OSError) as absent:
        raise Unaskable(f"{described(named)}, which this catalogue targets, could not be fetched or built: "
                        f"{absent}") from absent
    return described(named)


def release(where: pathlib.Path) -> str | None:
    """The lemonfiber a `targets.toml` names — a release, or a commit of lemonfiber's
    `main` — or nothing if it names neither."""
    try:
        read = tomllib.loads(where.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    commit = read.get(reader.COMMIT_KEY)
    if commit is not None:
        return str(reader.Target(str(commit), commit=True))
    return read.get(reader.RELEASE_KEY)


def targeted(theirs: pathlib.Path, asked: pathlib.Path = OURS) -> str:
    """Which release the author proved against, against the one these checks ran.

    Two different facts, and `targets.toml` says so: the plugin's is the author's
    claim, this catalogue's is the build the checks were made on. A disagreement is
    not a fault — a plugin proved against an older release may be perfectly good —
    but it is the thing a reviewer most wants told rather than left to notice.
    """
    ours = release(asked)
    said = release(theirs)
    if said is None:
        return "its targets.toml names neither a lemonfiber release nor a commit"
    if ours is None or said == ours:
        return f"proved by its author against {said}, which is what these checks ran"
    return f"proved by its author against {said}; these checks ran {ours}"


def declared_in(report: pathlib.Path) -> list[str]:
    """Every assertion the report the proofs left says fails as declared, each named.

    Read from the report rather than from what was printed, because the report is the
    record: what it says fails as declared is what a reviewer is told fails as declared.
    """
    written = json.loads(report.read_text(encoding="utf-8"))
    return [
        f"{entry['kind']} {entry['id']}, not counted as passed, {reader.as_declared(one)}"
        for entry in written["proofs"]
        for one in entry.get("declared", [])
    ]


def one(plugin: dict, its_own: bool = False) -> tuple[bool, list[str]]:
    """One registration, or the template, and everything that has to hold for it; asked
    under its own `targets.toml` where `its_own`, and this catalogue's otherwise."""
    with tempfile.TemporaryDirectory() as box:
        source = pathlib.Path(box) / "source"
        why = fetched(plugin["origin"], plugin["revision"], source)
        if why is not None:
            return False, [f"the revision named could not be fetched: {why}"]
        try:
            manifest = tomllib.loads(tree.contained(source, tree.MANIFEST).read_text(encoding="utf-8"))
        except (tree.Unreadable, OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
            return False, [f"the revision named has no {tree.MANIFEST} that can be read: {unread}"]
        undeclared = entries_module.undeclared(plugin, manifest)
        if undeclared:
            return False, undeclared
        if not its_own:
            return holds(source, targets=OURS)
        if not tree.held_file(source, TARGETS):
            return False, [f"the revision named has no {TARGETS} at its root"]
        targets = tree.contained(source, TARGETS)
        why = fetched_for(targets)
        if why is not None:
            return False, [why]
        return holds(source, targets=targets)


def holds(
    source: pathlib.Path, carried: list[str] | None = None, targets: pathlib.Path = OURS
) -> tuple[bool, list[str]]:
    """Everything that has to hold for a revision already fetched into `source`, carrying
    `carried` in place of `fixtures/` where it names a bundled plugin's tree."""
    said: list[str] = []
    with tempfile.TemporaryDirectory() as box:
        work = pathlib.Path(box) / "work"
        work.mkdir()

        why = assembled(source, work, carried, targets)
        if why is not None:
            return False, [why]

        # One pass by the release: the manifest against what it publishes and the rules
        # that read a manifest whole, the static reach REPO-R61 asks for among them. A
        # capability in `[requires]` the release does not offer a plugin is reported by
        # the release and not refused here, as in every plugin repository.
        held = ran(sys.executable, str(work / ".github/reader/reader.py"), "manifest", at=work)
        if held.returncode != 0:
            return False, [held.stdout.strip() or held.stderr.strip()]
        said.append("lemonfiber refuses nothing about this manifest")

        proved = ran(sys.executable, str(work / ".github/reader/reader.py"), "proofs", at=work)
        if proved.returncode != 0:
            return False, [proved.stdout.strip() or proved.stderr.strip()]
        said.append(proved.stdout.strip().splitlines()[-1])
        try:
            said.extend(declared_in(work / reader.REPORT.name))
        except (OSError, ValueError, KeyError) as unread:
            return False, [f"the proofs ran and left no report that can be read: {unread}"]

        said.append(targeted(work / THEIRS, targets))
    return True, said


def subjects(template: bool, only: str | None) -> tuple[list[dict], int | None]:
    """What this run holds to everything: the template, or the registrations, `only` one of
    them where it names one; with the exit code instead where there is nothing to hold."""
    if template:
        return [TEMPLATE], None
    try:
        found = entries_module.entries()
    except entries_module.Refusal as refused:
        print(f"::error::{refused}")
        return [], 1
    if only:
        found = [plugin for plugin in found if plugin["id"] == only]
        if not found:
            print(f"::error::nothing registered is called {only!r}")
            return [], 2
    if not found:
        print("No plugins are registered yet, so there is nothing to hold to anything.")
        return [], 0
    return found, None


def reported(found: list[dict], its_own: bool, template: bool) -> int:
    """Each subject held to everything and said, then how many held, as an exit code."""
    refused = 0
    for plugin in found:
        held, said = one(plugin, its_own)
        mark = "ok  " if held else "FAIL"
        print(f"  {mark} {plugin['id']} @ {plugin['revision'][:12]}")
        for line in said:
            print(f"         {line}")
        if not held:
            refused += 1
            unheld = UNHELD_TEMPLATE if template else UNHELD_REGISTRATION
            print(f"::error::{plugin['id']} {unheld}")

    print(
        f"\n{len(found) - refused} of {len(found)} hold. Proofs ran against recorded "
        "responses, which is a claim about what a plugin declares rather than about a "
        "service that answered."
    )
    return 1 if refused else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", metavar="ID", help="one registration rather than all of them")
    parser.add_argument(
        "--template",
        action="store_true",
        help="the template an author starts from, rather than the registrations",
    )
    args = parser.parse_args()

    if args.template and args.only:
        print("::error::--template and --only name different subjects, so ask one of them")
        return 2

    found, finished = subjects(args.template, args.only)
    if finished is not None:
        return finished

    try:
        its_own = asked_under_its_own(args.template)
        version = described(target()) if its_own else a_reader_is_here()
    except Unaskable as unasked:
        print(f"::error::{unasked}")
        return 2
    if its_own:
        print(f"This catalogue targets {version}; the template is asked of the lemonfiber its own "
              f"{TARGETS} names (REPO-R56).\n")
    else:
        print(f"Asked of {version}, which this catalogue targets.\n")

    return reported(found, its_own, args.template)


if __name__ == "__main__":
    sys.exit(main())
