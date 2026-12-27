"""Which lemonfiber a run asks a plugin under, and the schema line it hands the reader
(`REPO-R56`, `F10-R17`, `OPS-R89`); run by `bundle.py --self-test` through `test_bundle`."""

from __future__ import annotations

import pathlib
import tempfile

import check
from test_bundle import A_COMMIT, Case, refuses


def target_shapes() -> list[Case]:
    """`check.target` takes a release or a full commit of lemonfiber's main, and refuses
    anything else (`REPO-R56`)."""
    commit = A_COMMIT
    said = {
        "a release taken": ('lemonfiber = "0.17.0"\n', False),
        "a full commit of main taken": (f'commit = "{commit}"\n', False),
        "a short commit refused": (f'commit = "{commit[:12]}"\n', True),
        "a commit in capitals refused": (f'commit = "{commit.upper()}"\n', True),
        "a release and a commit both refused": (f'lemonfiber = "0.17.0"\ncommit = "{commit}"\n', True),
        "neither a release nor a commit refused": ('note = "nothing"\n', True),
        "a release that is not text refused": ("lemonfiber = 17\n", True),
        "a targets.toml that is not TOML refused": ("lemonfiber = \n", True),
    }
    cases: list[Case] = []
    kept = check.reader.TARGETS
    with tempfile.TemporaryDirectory() as box:
        check.reader.TARGETS = pathlib.Path(box) / "targets.toml"
        try:
            for what, (text, refused) in said.items():
                check.reader.TARGETS.write_text(text, encoding="utf-8")
                cases.append((what, refused, refuses(check.target, check.Unaskable)))
        finally:
            check.reader.TARGETS = kept
    named = check.reader.Target(commit, commit=True)
    cases.append(("a commit reported as main's", True, check.described(named) == f"lemonfiber at {commit}"))
    cases.append(("a release reported by its number", True,
                  check.described(check.reader.Target("0.17.0", commit=False)) == "lemonfiber 0.17.0"))
    return cases


def template_targets() -> list[Case]:
    """The template is asked under its own `targets.toml` while this catalogue targets a
    commit, and under this catalogue's otherwise; a registration always under this
    catalogue's (`REPO-R56`)."""
    commit = f'commit = "{A_COMMIT}"\n'
    release = 'lemonfiber = "0.16.0"\n'
    cases: list[Case] = []
    kept = check.reader.TARGETS, check.reader.CACHE
    with tempfile.TemporaryDirectory() as box:
        root = pathlib.Path(box)
        check.reader.TARGETS, check.reader.CACHE = root / "ours.toml", root / "cache"
        check.reader.CACHE.mkdir()
        try:
            for ours, template_own in ((commit, True), (release, False)):
                check.reader.TARGETS.write_text(ours, encoding="utf-8")
                said = "a commit" if template_own else "a release"
                asked = "its own" if template_own else "this catalogue's"
                cases.append((f"the template asked under {asked} targets.toml where this catalogue targets {said}",
                              template_own, check.asked_under_its_own(True)))
                cases.append((f"a registration asked under this catalogue's where it targets {said}",
                              False, check.asked_under_its_own(False)))
            source = root / "source"
            source.mkdir()
            (source / "plugin.toml").write_text('schema_version = 1\n', encoding="utf-8")
            (source / "targets.toml").write_text(release, encoding="utf-8")
            check.reader.TARGETS.write_text(commit, encoding="utf-8")
            for which, targets, expected in (("its own", source / "targets.toml", release),
                                             ("this catalogue's", check.reader.TARGETS, commit)):
                work = root / f"work-{len(cases)}"
                work.mkdir()
                check.assembled(source, work, [], targets)
                cases.append((f"the reader is handed {which} targets.toml", True,
                              (work / "targets.toml").read_text(encoding="utf-8") == expected
                              and (work / check.THEIRS).read_text(encoding="utf-8") == release))
            own = check.reader.schema_for(check.reader.Target("0.16.0", commit=False))
            ours = check.reader.schema_for(check.reader.Target(A_COMMIT, commit=True))
            for what, line, asked in (("its own targets.toml's schema", own, ours),
                                      ("another schema", ours.replace(A_COMMIT, "0" * 40), None)):
                (source / "plugin.toml").write_text(f"{check.reader.DIRECTIVE}{line}\nschema_version = 1\n",
                                                    encoding="utf-8")
                work = root / f"work-{len(cases)}"
                work.mkdir()
                check.assembled(source, work, [], check.reader.TARGETS)
                first, rest = (work / "plugin.toml").read_text(encoding="utf-8").split("\n", 1)
                cases.append((f"a schema line naming {what} is "
                              + ("asked as the schema of the lemonfiber asked" if asked else "left for the reader"),
                              True, first == f"{check.reader.DIRECTIVE}{asked or line}" and rest == "schema_version = 1\n"))
        finally:
            check.reader.TARGETS, check.reader.CACHE = kept
    return cases


def stand_ins_judged() -> list[Case]:
    """Each stand-in a manifest names is laid where lemonfiber judges the manifest, and none
    of them where it could be run or take another file's place (`ARCH-R950`, `ARCH-R267`)."""
    outside, hidden, program, reader_file, gone = (
        "../outside.json", ".github/reader/json.json", "stand-ins/run.py", "targets.json", "stand-ins/gone.json")
    named = ["stand-ins/a.example.json", hidden, program, reader_file, gone, outside, "stand-ins/link.json"]
    hosts = ", ".join(f'"h{at}.example" = "{path}"' for at, path in enumerate(named))
    manifest = f'schema_version = 1\n[[service]]\nid = "komga"\nstand_ins = {{ {hosts} }}\n'
    cases: list[Case] = []
    with tempfile.TemporaryDirectory() as box:
        source = pathlib.Path(box) / "source"
        for path in named:
            if path not in (gone, outside, "stand-ins/link.json"):
                (source / path).parent.mkdir(parents=True, exist_ok=True)
                (source / path).write_text("theirs", encoding="utf-8")
        (source.parent / "outside.json").write_text("theirs", encoding="utf-8")
        (source / "stand-ins/link.json").symlink_to(source.parent / "outside.json")
        (source / "plugin.toml").write_text(manifest, encoding="utf-8")
        work = pathlib.Path(box) / "deep" / "work"
        work.mkdir(parents=True)
        (work / reader_file).write_text("ours", encoding="utf-8")
        check.standing_in(source, work)
        laid = sorted(one.relative_to(work).as_posix() for one in work.rglob("*") if one.is_file())
        cases.append(("a stand-in the manifest names laid for the reader, and no other file", True,
                      laid == ["stand-ins/a.example.json", reader_file]))
        cases.append(("a stand-in named over a file already there left out", True,
                      (work / reader_file).read_text(encoding="utf-8") == "ours"))
        cases.append(("a stand-in named outside the tree left out", False,
                      (work.parent / "outside.json").exists()))
        listed = [path for path, _ in check.tree.read(source, check.tree.manifest_of(source))]
        cases.append(("a stand-in is no part of the tree a pin is held to", True, listed == ["plugin.toml"]))
    return cases


def links_refused() -> list[Case]:
    """A fetched revision whose `plugin.toml` or `targets.toml` is a symbolic link is
    refused rather than read where the link points."""
    plugin = {"origin": "https://github.com/lemonfiber-plugins/komga", "revision": A_COMMIT}
    cases: list[Case] = []
    kept = check.fetched
    with tempfile.TemporaryDirectory() as box:
        outside = pathlib.Path(box) / "outside"
        outside.mkdir()
        (outside / "plugin.toml").write_text("schema_version = 1\n", encoding="utf-8")
        (outside / "targets.toml").write_text('lemonfiber = "0.16.0"\n', encoding="utf-8")

        def linking(*names: str):
            def laid(origin: str, revision: str, into: pathlib.Path) -> None:
                into.mkdir(parents=True)
                for name in ("plugin.toml", "targets.toml"):
                    if name in names:
                        (into / name).symlink_to(outside / name)
                    else:
                        (into / name).write_text((outside / name).read_text(encoding="utf-8"), encoding="utf-8")
            return laid

        try:
            check.fetched = linking("plugin.toml")
            held, said = check.one(plugin)
            refused = "the revision named has no plugin.toml that can be read: plugin.toml is outside the tree"
            cases.append(("a plugin.toml reached through a symbolic link refused", True,
                          not held and said == [refused]))
            check.fetched = linking("targets.toml")
            held, said = check.one(plugin, its_own=True)
            cases.append(("the template's targets.toml reached through a symbolic link refused", True,
                          not held and said == ["the revision named has no targets.toml at its root"]))
        finally:
            check.fetched = kept
    return cases


def cases() -> list[Case]:
    """Every case this module holds."""
    return [*target_shapes(), *template_targets(), *stand_ins_judged(), *links_refused()]
