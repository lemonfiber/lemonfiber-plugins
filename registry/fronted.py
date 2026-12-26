"""That each adapter a pinned plugin runs was built for the upstream image its manifest names.

An adapter carries the digest of the image it fronts, read from its own tree's `plugin.toml`
when it is built, and lists that release alone in `about`. lemonfiber refuses to install a
plugin whose adapter lists another digest than the one its manifest pins (F14-R13), so a
revision that moved the upstream's pin and not yet the adapter's is one nobody can install.
The tree an adapter image was built from is the one its tag names, as `keyed` reads it.
"""

from __future__ import annotations

import keyed
import parts


def digests(manifest: dict) -> dict[str, str]:
    """The digest a manifest pins each of its services by, for each it pins one for."""
    return {one["id"]: one["digest"] for one in parts.services_of(manifest)
            if isinstance(one.get("id"), str) and isinstance(one.get("digest"), str)}


def problems(pin: dict, manifest: dict) -> list[str]:
    """Each adapter lemonfiber builds that `pin`'s manifest runs in front of an image other than
    the one its own tree names, or a `keyed.Refusal` where that tree cannot be read."""
    pinned = digests(manifest)
    said = []
    for service in keyed.owned(manifest):
        upstream = service.get("fronts")
        if not isinstance(upstream, str):
            continue
        built = digests(keyed.built_source(pin, service).manifest).get(upstream)
        if built != pinned.get(upstream):
            said.append(
                f"service {service.get('id')} runs {service.get('image')} at {service.get('tag')}, built "
                f"for {upstream} at {built or 'no digest'}, and the manifest pins {upstream} at "
                f"{pinned.get(upstream) or 'no digest'}: a revision ships only once its adapter is "
                "built for the image it names"
            )
    return said
