"""What a schema 2 bundle holds each pinned part's manifest to, and what holds across them.

Per part (ARCH-R266, ARCH-R96, ARCH-R97, ARCH-R222, ARCH-R270, ARCH-R272, ARCH-R285, F2-R5,
OPS-R86, REPO-R92): its stage, its services, its fills, its forms, its licence, its release,
and, from its origin's tree, that it runs the image it builds rather than what that image
builds on. Which repository builds an image is read from the image's name alone (REPO-R112).
An offered plugin is held to the same at its own stage, `offered`, but for its licence: its
services are no bundled service (ARCH-R394, F2-R5).
No copy declares a stack table, `[[profile]]`, `[[form]]` or `[[removed]]` (ARCH-R265).
Across the parts: the reserved register of ids, published ports and proxy hostnames,
those the proxy's configuration answers on read by `proxied` (ARCH-R269), and the
services and asks the bundle's wiring names (ARCH-R268).
"""

from __future__ import annotations

import functools
import pathlib
import re

import proxied
import tree

ASSEMBLED = "assembled"
OFFERED = "offered"
#: The organisation holding the core and every repository but the first-party plugins'.
CORE_ORG = "lemonfiber"
#: The organisation holding every first-party plugin's repository (REPO-R94).
PLUGINS_ORG = "lemonfiber-plugins"
ORGS = (CORE_ORG, PLUGINS_ORG)
#: Where both organisations' repositories are, as an origin names them.
FORGE = "https://github.com/"
OWN_ORIGINS = tuple(f"{FORGE}{org}/" for org in ORGS)
#: Where both organisations publish the images they build.
REGISTRY = "ghcr.io"
#: The core's repository, whose image is named for it.
CORE = "lemonfiber"
#: What a repository in `lemonfiber` building a service's image is called before its id.
IMAGE_REPOSITORY = "lemonfiber-"
#: A repository's or an image's last part: lowercase words joined by single dashes.
NAME = re.compile(r"\A[a-z0-9]+(?:-[a-z0-9]+)*\Z")
#: How an adapter image published before REPO-R112 ends, `ghcr.io/lemonfiber/<id>-adapter`,
#: and what the repository that built it, `lemonfiber/plugin-<id>`, was called before its id.
LEGACY_ADAPTER = "-adapter"
LEGACY_REPOSITORY = "plugin-"
OWN_LICENCE = "Hippocratic-3.0"
OSI = pathlib.Path(__file__).resolve().parent / "spdx_osi.txt"
CRITICAL = "critical"
EGRESS_GUARD = "egress-guard"
HOUSEHOLD = "lan"
DOCKERFILE = "Dockerfile"
STACK_ONLY = ("profile", "form", "removed")
REFERENCE = re.compile(r"((?:[^@/:]+(?::\d+)?/)?[^@:]+)(?::[^@/]+)?(?:@sha256:[0-9a-f]{64})?", re.ASCII)

Register = dict[tuple[str, str], set[str]]


def contract(spoken: str) -> str:
    """The capability a `speaks` entry names, without its major."""
    return spoken.partition("@")[0]


def listed(table: dict, key: str) -> list:
    """A list a manifest table holds under `key`, or nothing where it holds no list."""
    value = table.get(key)
    return value if isinstance(value, list) else []


def services_of(manifest: dict) -> list[dict]:
    """Every service a manifest declares."""
    return [one for one in listed(manifest, "service") if isinstance(one, dict)]


def adapters_of(services: list[dict]) -> list[dict]:
    """The services that speak a contract: the plugin's adapters."""
    return [one for one in services if listed(one, "speaks")]


def segments_of(image: str) -> list[str]:
    """The registry, owner and names `image` is made of, its tag and digest aside, or none where
    it is no image reference."""
    found = REFERENCE.fullmatch(image.partition("@")[0])
    return found.group(1).split("/") if found else []


def nested(image: str) -> bool:
    """Whether `image` is one a plugin's repository builds of an upstream for one of its services,
    `ghcr.io/lemonfiber-plugins/<id>/<service>` (REPO-R112)."""
    match segments_of(image):
        case [registry, owner, name, service]:
            return (registry, owner) == (REGISTRY, PLUGINS_ORG) and all(NAME.match(one) for one in (name, service))
        case _:
            return False


def origin_building(image: str) -> str | None:
    """The origin of the repository either organisation builds `image` in, its tag and digest
    aside, or none where it is an upstream's (REPO-R112): `ghcr.io/lemonfiber/lemonfiber` in
    `lemonfiber/lemonfiber`, `ghcr.io/lemonfiber/<id>` in `lemonfiber/lemonfiber-<id>`, and
    `ghcr.io/lemonfiber-plugins/<id>` and `ghcr.io/lemonfiber-plugins/<id>/<service>` in
    `lemonfiber-plugins/<id>`. An adapter published before REPO-R112,
    `ghcr.io/lemonfiber/<id>-adapter`, was built in `lemonfiber/plugin-<id>`, which is the
    repository its certificate names."""
    if nested(image):
        return f"{FORGE}{PLUGINS_ORG}/{segments_of(image)[2]}"
    segments = segments_of(image)
    if len(segments) != 3 or segments[0] != REGISTRY or not NAME.match(segments[2]):
        return None
    _, owner, name = segments
    if owner == PLUGINS_ORG:
        return f"{FORGE}{PLUGINS_ORG}/{name}"
    legacy = name.removesuffix(LEGACY_ADAPTER)
    if owner == CORE_ORG and legacy != name and NAME.match(legacy):
        return f"{FORGE}{CORE_ORG}/{LEGACY_REPOSITORY}{legacy}"
    if owner == CORE_ORG:
        return f"{FORGE}{CORE_ORG}/{name if name == CORE else IMAGE_REPOSITORY + name}"
    return None


def image_built_by(origin: str) -> str | None:
    """The image the repository at `origin` builds, or none where it builds none by the rule
    `origin_building` reads."""
    owner, _, name = origin.removeprefix(FORGE).partition("/")
    candidates = (f"{REGISTRY}/{owner}/{name}", f"{REGISTRY}/{owner}/{name.removeprefix(IMAGE_REPOSITORY)}")
    return next((image for image in candidates if origin_building(image) == origin), None)


def built_of(services: list[dict]) -> list[dict]:
    """The services running an image either organisation builds: what makes a plugin one that
    builds an image."""
    return [one for one in services if origin_building(str(one.get("image", ""))) is not None]


def legacy_origin(pin: dict) -> str | None:
    """The repository a plugin in `lemonfiber-plugins` was held in before REPO-R94, which built
    the adapter images published before REPO-R112, or none for any other origin."""
    if pin["origin"] != f"{FORGE}{PLUGINS_ORG}/{pin['id']}":
        return None
    return f"{FORGE}{CORE_ORG}/{LEGACY_REPOSITORY}{pin['id']}"


def published_of(pin: dict, services: list[dict]) -> list[dict]:
    """The services running the image the pin's own origin publishes at its tag, or built there
    before it moved (OPS-R86, OPS-R93). One it builds of an upstream is tagged at that upstream's
    release instead."""
    own = {pin["origin"], legacy_origin(pin)} - {None}
    images = ((one, str(one.get("image", ""))) for one in services)
    return [one for one, image in images if origin_building(image) in own and not nested(image)]


def filled_by(services: list[dict]) -> set[str]:
    """Every capability the services provide or speak."""
    filled = {name for one in services for name in listed(one, "provides") if isinstance(name, str)}
    return filled | {contract(name) for one in services for name in listed(one, "speaks") if isinstance(name, str)}


@functools.cache
def osi() -> frozenset[str]:
    """The OSI-approved SPDX identifiers a first-party plugin's licence may be."""
    lines = OSI.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))


def plugin_of(manifest: dict) -> dict:
    """A manifest's `[plugin]` table, or nothing where it has none."""
    plugin = manifest.get("plugin")
    return plugin if isinstance(plugin, dict) else {}


def built_on(dockerfile: str) -> str | None:
    """The image the last `FROM` of `dockerfile` names, its flags, tag, digest and stage aside."""
    stages = [line.split()[1:] for line in dockerfile.splitlines()
              if line.split()[:1] and line.split()[0].upper() == "FROM"]
    words = [word for word in (stages[-1] if stages else []) if not word.startswith("--")]
    found = REFERENCE.fullmatch(words[0]) if words else None
    return found.group(1) if found else None


def unshipped_problems(pin: dict, manifest: dict, root: pathlib.Path) -> list[str]:
    """A built part's revision, its origin's tree in `root`, whose service of its id still runs
    the image its `Dockerfile` builds on, at any digest, rather than the image its origin
    builds: one that ships nothing, since what it installs is the upstream its `Dockerfile`
    adapts (ARCH-R285)."""
    try:
        dockerfile = tree.contained(root, DOCKERFILE)
    except tree.Unreadable as unread:
        return unread.problems
    if not dockerfile.is_file():
        return []
    base = built_on(dockerfile.read_text(encoding="utf-8", errors="replace"))
    name = pin["id"]
    own = image_built_by(pin["origin"])
    built = f"{own}, the image it builds" if own else "the image it builds"
    return [
        f"service {name} runs {service.get('image')}, the image its {DOCKERFILE} builds on, not "
        f"{built}: a revision ships only once the first pin of that image merges"
        for service in services_of(manifest)
        if service.get("id") == name and base is not None
        and service.get("image") != own and service.get("image") == base
    ]


def assembled_problems(name: str, manifest: dict, services: list[dict]) -> list[str]:
    """An assembled part is one service of its id, speaking no contract, its claims recorded under
    `recordings/<id>/`."""
    said = []
    if len(services) != 1:
        said.append(f"it is assembled and declares {len(services)} services, not exactly one")
    said += [f"it is assembled and service {service.get('id')!r} speaks {listed(service, 'speaks')}"
             for service in adapters_of(services)]
    if services and services[0].get("id") != name:
        said.append(f"it is assembled and its one service is {services[0].get('id')!r}, not {name!r}")
    said += [f"it is assembled and its claim names the recording {recording}, outside recordings/{name}/"
             for recording in tree.recordings(manifest.get("claim"))
             if not recording.startswith(f"recordings/{name}/")]
    return said


def installed_problems(name: str, services: list[dict]) -> list[str]:
    """An installed part's service of its id replaces it, and no service names an in-process adapter."""
    taking = [service for service in services if service.get("id") == name]
    said = []
    if not taking:
        said.append(f"it is installed and declares no service {name!r} to take the part's place")
    elif taking[0].get("replaces") != name:
        said.append(f"it is installed and service {name}.replaces is {taking[0].get('replaces')!r}, not {name!r}")
    said += [f"it is installed and service {service.get('id')}.api names an in-process adapter"
             for service in services if "api" in service]
    return said


def offered_problems(services: list[dict]) -> list[str]:
    """An offered plugin takes the place of no part, so no service of it declares `replaces`
    (ARCH-R394)."""
    return [f"it is offered and service {service.get('id')} declares replaces, though it takes no part's place"
            for service in services if "replaces" in service]


def service_problems(service: dict) -> list[str]:
    """One service of a first-party part: `replaces`, `reaches` and `asks_for`, and `critical`."""
    where = f"service {service.get('id')}"
    said = []
    if "replaces" in service and service["replaces"] != service.get("id"):
        said.append(f"{where}.replaces {service['replaces']!r} is not its own id")
    if "reaches" not in service or "asks_for" not in service:
        said.append(f"{where} does not declare both reaches and asks_for")
    elif not isinstance(service["asks_for"], str) or not service["asks_for"].strip():
        said.append(f"{where}.asks_for is blank")
    if service.get("criticality") == CRITICAL and service.get("shape") != EGRESS_GUARD:
        said.append(f"{where} is critical without shape = {EGRESS_GUARD!r}")
    return said


def beside(profiles: list[dict]) -> set[str]:
    """The profiles that run beside whichever forms run, which no form lists (ARCH-R410)."""
    return {str(row.get("id")) for row in profiles if isinstance(row, dict) and row.get("beside") is True}


def forms_problems(pin: dict, plugin: dict, forms: list[dict], profiles: list[dict]) -> list[str]:
    """`[plugin].forms` names exactly the forms whose closure holds the pin's profile, or every
    form where that profile runs beside them (ARCH-R410)."""
    profile = pin["profile"]
    if profile in beside(profiles):
        wanted = sorted(str(form.get("id")) for form in forms)
        why = f"profile {profile!r} runs beside every form, and the forms are {wanted}"
    else:
        wanted = sorted(str(form.get("id")) for form in forms if profile in listed(form, "profiles"))
        why = f"the forms whose closure holds profile {profile!r} are {wanted}"
    declared = listed(plugin, "forms")
    if sorted(map(str, declared)) == wanted:
        return []
    return [f"[plugin].forms is {declared}, and {why}"]


def licence_problems(plugin: dict, built: list[dict]) -> list[str]:
    """An OSI licence, or `Hippocratic-3.0` for lemonfiber's own code, an upstream under either
    organisation, in an image it builds (F2-R5)."""
    licence = plugin.get("license")
    if str(plugin.get("upstream", "")).startswith(OWN_ORIGINS) and built:
        return [] if licence == OWN_LICENCE else [
            f"its licence is {licence!r}, and lemonfiber's own code with its own image carries {OWN_LICENCE}"
        ]
    return [] if licence in osi() else [f"its licence {licence!r} is not an OSI identifier"]


def release_problems(pin: dict, services: list[dict]) -> list[str]:
    """A release only on a part that builds an image, every image its own repository publishes
    tagged at it (OPS-R86, OPS-R93)."""
    if "release" not in pin:
        return []
    published = published_of(pin, services)
    said = [] if published else [f"it names release {pin['release']}, and it builds no image, so the train never tags it"]
    return said + [
        f"the image service {service.get('id')!r} is tagged {service.get('tag')!r}, not the pinned "
        f"release {pin['release']!r}"
        for service in published
        if service.get("tag") != pin["release"]
    ]


def stage_problems(pin: dict, manifest: dict, services: list[dict]) -> list[str]:
    """What a pin's stage asks of its manifest's services."""
    if pin["stage"] == ASSEMBLED:
        return assembled_problems(pin["id"], manifest, services)
    if pin["stage"] == OFFERED:
        return offered_problems(services)
    return installed_problems(pin["id"], services)


def part_problems(pin: dict, manifest: dict, forms: list[dict], profiles: list[dict]) -> list[str]:
    """Everything a schema 2 pin's manifest has to say for it."""
    name = pin["id"]
    plugin = plugin_of(manifest)
    services = services_of(manifest)
    built = built_of(services)
    said = [] if plugin.get("id") == name else [f"the copy declares [plugin].id {plugin.get('id')!r}, not {name!r}"]
    said += [f"the copy declares [[{table}]], which only the bundle declares (ARCH-R265)"
             for table in STACK_ONLY if table in manifest]
    said += stage_problems(pin, manifest, services)
    said += [line for service in services for line in service_problems(service)]
    filled = filled_by(services)
    said += [f"fills {it!r}, which no service of the copy provides or speaks" for it in pin["fills"]
             if it not in filled]
    licensed = [] if pin["stage"] == OFFERED else licence_problems(plugin, built)
    return [*said, *forms_problems(pin, plugin, forms, profiles), *licensed, *release_problems(pin, services)]


def fenced_problems(manifest: dict, fence: dict | None) -> list[str]:
    """Each service of a pinned plugin that runs behind a fence, where the bundle pins no
    fence image for it to run behind (ARCH-R363)."""
    if fence is not None:
        return []
    return [f"its service {service.get('id')!r} is fenced, and the bundle pins no [fence] image"
            for service in services_of(manifest)
            if isinstance(service.get("network"), dict) and service["network"].get("fenced") is True]


def egressed_problems(manifest: dict, egress: dict | None) -> list[str]:
    """Each service of a pinned plugin that declares `egress`, where the bundle pins no
    egress image to carry it out (ARCH-R498)."""
    if egress is not None:
        return []
    return [f"its service {service.get('id')!r} declares egress, and the bundle pins no [egress] image"
            for service in services_of(manifest) if "egress" in service]


def hostnames_of(manifest: dict) -> list[tuple[str, str]]:
    """Each label a plugin's household services are proxied at, with the service."""
    services = services_of(manifest)
    alone = str(services[0].get("id")) if len(services) == 1 else None
    wired = {str(row.get("service", alone)): row["hostname"] for row in listed(manifest, "wiring")
             if isinstance(row, dict) and "hostname" in row}
    return [
        (str(wired.get(str(service.get("id")), service.get("id"))), str(service.get("id")))
        for service in services
        if service.get("bind") == HOUSEHOLD and service.get("port") is not None
    ]


def ports_of(service: dict) -> list[object]:
    """Every port a service publishes on the host."""
    published = [row.get("port") for row in listed(service, "publish") if isinstance(row, dict)]
    return [port for port in (service.get("port"), *published) if port is not None]


def exporters_of(service: dict) -> proxied.Exporters:
    """The port a service answers its metrics on, where it publishes nothing from it."""
    rows = [service, *(row for row in listed(service, "publish") if isinstance(row, dict))]
    inside = {row.get("listens", row.get("port")) for row in rows}
    metrics = service.get("metrics")
    port = metrics.get("port") if isinstance(metrics, dict) else None
    return frozenset({port} - inside) if isinstance(port, int) else frozenset()


def held(register: Register, kind: str, value: object, name: str) -> None:
    """Record that `name` holds `value` of `kind`."""
    register.setdefault((kind, str(value)), set()).add(name)


def service_holdings(reserved: Register, name: str, part: dict) -> None:
    """Record every id, published port and household hostname `name`'s services hold."""
    for service in services_of(part):
        held(reserved, "id", service.get("id"), name)
        for port in ports_of(service):
            held(reserved, "port", port, name)
    for label, _ in hostnames_of(part):
        held(reserved, "hostname", label, name)


def proxy_holdings(reserved: Register, name: str, part: dict, root: pathlib.Path, owner: dict[str, str]) -> list[str]:
    """Record every label the proxy configuration `name` starts its services with answers on,
    held by the plugin of the pinned services it forwards to where they are all one plugin's,
    or by `name` where they are not, and say every file of it that cannot be read for that."""
    services = services_of(part)
    if not any(proxied.PROXY in listed(service, "provides") for service in services):
        return []
    found, refused = proxied.answered(root, {str(service.get("id")): exporters_of(service) for service in services})
    for label, targets in found:
        owners = {owner.get(target) for target in targets}
        held(reserved, "hostname", label, owners.pop() if len(owners) == 1 and None not in owners else name)
    return [f"{name}: {line} (ARCH-R269)" for line in refused]


def register(parts: dict[str, dict], roots: dict[str, pathlib.Path]) -> tuple[Register, list[str]]:
    """The reserved register: each id, port and hostname, and the plugins holding it, and every
    proxy configuration it cannot be read from (ARCH-R269)."""
    reserved: Register = {}
    unread: list[str] = []
    owner = {str(service.get("id")): name for name, part in parts.items() for service in services_of(part)}
    for name, part in parts.items():
        service_holdings(reserved, name, part)
        if name in roots:
            unread += proxy_holdings(reserved, name, part, roots[name], owner)
    return reserved, unread


def wiring_named(row: dict) -> str:
    """How a wiring is named in what is said about it."""
    said = f"asks {row['asks']!r}" if "asks" in row else f"to {row.get('to')!r}"
    return f"[[wiring]] {row.get('by')!r} {said}"


def asked_problems(row: dict, part: dict, services: dict[str, tuple[str, dict]]) -> list[str]:
    """A choice of filler: `by`'s plugin asks the capability, not of each, and `filled_by` fills it."""
    where = wiring_named(row)
    alone = len(services_of(part)) == 1
    asked = [ask for ask in listed(part, "ask") if isinstance(ask, dict)
             and ask.get("capability") == row["asks"]
             and ask.get("service", row["by"] if alone else None) == row["by"]]
    said = []
    if not asked:
        said.append(f"{where}: {row['by']}'s plugin asks no {row['asks']!r} in its [[ask]]")
    elif any(ask.get("each") is True for ask in asked):
        said.append(f"{where}: {row['by']} asks {row['asks']!r} of each filler, so there is none to choose")
    if row.get("filled_by") in services and row["asks"] not in filled_by([services[row["filled_by"]][1]]):
        said.append(f"{where}: {row['filled_by']} neither provides nor speaks {row['asks']!r}")
    return said


def across(wirings: list[dict], parts: dict[str, dict], roots: dict[str, pathlib.Path]) -> list[str]:
    """What holds across the pinned plugins: the reserved register, and the wiring's services and asks."""
    reserved, problems = register(parts, roots)
    problems += [
        f"{kind} {value!r} is reserved by {' and '.join(sorted(holders))} (ARCH-R269)"
        for (kind, value), holders in sorted(reserved.items())
        if len(holders) > 1
    ]
    services = {str(service.get("id")): (name, service) for name, part in parts.items()
                for service in services_of(part)}
    for row in wirings:
        problems += [f"{wiring_named(row)}: {key} {row[key]!r} is no service of a pinned plugin"
                     for key in ("by", "to", "filled_by") if key in row and row[key] not in services]
        if "asks" in row and row.get("by") in services:
            problems += asked_problems(row, parts[services[row["by"]][0]], services)
    return problems
