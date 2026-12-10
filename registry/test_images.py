"""The images the bundle pins apart from its parts, the fence's and the egress guard's, each
against the shape it exists to refuse, and each held to the services that need it; run by
`bundle.py --self-test` through `test_bundle`."""

from __future__ import annotations

from test_bundle import EMPTY, PINS, STACK, Case, changed, offline, refuses, stack_of

import bundle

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


def cases() -> list[Case]:
    """Every case here."""
    return [*fence_shapes(), *egress_shapes(), *fenced_held(), *egressed_held()]
