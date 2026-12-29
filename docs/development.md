# Registering a plugin, and how this repository is checked

For plugin authors and the people who maintain this list. What the list is for
the people who run a stack is in the [README](../README.md).

This repository is the registry: where a plugin is registered to be found.

**It is not a dependency.** Publishing a plugin needs nothing beyond a git
repository. lemonfiber installs a plugin from a source the operator names, reads
nothing from this repository to do it, and validates a plugin the same way
wherever it came from.
An author who never registers still has a working, installable plugin. What
registering adds is that somebody read it, and that an operator can find it
without being told the URL: an install by name resolves the name through the
signed index each release of this repository publishes, and installs the
revision it names. The
[plugin catalogue requirements](https://github.com/lemonfiber/spec/blob/main/10-functional/features/f-extensibility/f5-plugin-catalogue.md)
are the full account.

**It is not a mirror.** An entry records *where* a plugin is and the revision of
it that was read — never a copy. The plugin's own repository owns its manifest,
its recordings and its proofs, and a second copy here would be a second answer to
*what does this plugin declare*, with nothing to say which of the two an operator
installed. lemonfiber refuses two plugins of the same name from different
origins; a registry of copies would manufacture that case rather than refuse it.

## What is in it

```
plugins/
└── <id>.toml            where it is, and the revision somebody read
bundle/
├── bundle.toml          the default bundle: each first-party plugin, pinned
├── icons/               the pictures the dashboard shows, named by icons.toml
└── plugins/             a copy of each pinned plugin: <id>.toml at schema 1,
                         <id>/ holding its tree at schema 2
```

An entry is a pointer and nothing else:

```toml
schema = 1

[plugin]
id       = "komga"
origin   = "https://github.com/lemonfiber-plugins/komga"
revision = "8fa05ba718f70624f2c122f8c0371d47e6c90d0e"
note     = "Read comics, manga and digital magazines in a browser, and on the reading apps you already use."
```

An entry may also name who signs the plugin's pinned images, one
`[[plugin.key]]` each, naming the `service` whose image it signs: a P-256 public
key as SPKI PEM, or a Sigstore keyless identity as the OIDC `issuer`, the
`subject` its certificate names and the source `repository` the certificate names
the build as running in. The repository is matched too because a build calling a
shared workflow is issued a certificate whose subject names that workflow, the same
for every repository calling it; it is written as the certificate writes it, with no
trailing slash or `.git`.

```toml
[[plugin.key]]
service = "komga"
pem     = """
-----BEGIN PUBLIC KEY-----
…
-----END PUBLIC KEY-----
"""

[[plugin.key]]
service    = "komga"
issuer     = "https://token.actions.githubusercontent.com"
subject    = "https://github.com/<owner>/<repository>/.github/workflows/<workflow>.yml@refs/heads/main"
repository = "https://github.com/<owner>/<repository>"
```

The index the catalogue signs carries them (`F5-R17`), and an install checks
each pinned image against the keys named for its service: an image whose
signature none of them made is refused (`F3-R36`), and one the registry offers no
signature for, or one no key is named for, is installed as unproven (`F3-R37`).
CI refuses a key lemonfiber cannot read, one naming no service, and one naming a
service the manifest at the entry's revision does not declare (`F5-R16`).

`note` is what the plugin gives the person who runs it, in one sentence. The
README's table of plugins says the same thing, and moves with it.

`revision` is a full commit and never a tag or a branch, because review is of a
tree rather than of a name: a name can be repointed after it was read, which is
the whole of what registering it was for. Moving a plugin forward is a pull
request moving that one line, and that is the same person reading again.

## The default bundle

`bundle/bundle.toml` is the set of first-party plugins every stack is built
from, as the
[bundle contract](https://github.com/lemonfiber/spec/blob/main/20-architecture/contracts/bundle.md)
states it. lemonfiber embeds this repository and compiles the bundle in. It is
the one place this repository holds a copy of what a plugin publishes. The
file's own comments describe each field. `registry/bundle.py` reads it at
`schema = 1` and `schema = 2`, and refuses any other schema, naming both.

At **schema 1** the bundle pins each plugin by its release, the revision whose
manifest names that release's image, and the digest of that manifest, and
`bundle/plugins/<id>.toml` holds the manifest itself, copied byte for byte. Each
copy's adapter service, the one that `speaks`, is tagged at the release.

At **schema 2** the bundle also declares the stack's `[[profile]]`, `[[form]]`,
`[[wiring]]` and `[[removed]]` tables, and each `[[plugin]]` names its
`revision`, the digests of its `manifest` and its `tree`, what it `fills`, its
`stage` (`assembled` or `installed`), its `profile` and the upstream's
`last_release`. It names a `release` only where the plugin builds an image, one
of its services running an image lemonfiber builds, and every such image its
origin builds is then tagged at it. A release is three numbers without a `v`,
because the train tags no pre-release. `bundle/plugins/<id>/` holds the plugin's tree at
the pinned revision, each file at its path in the plugin's repository.

### The pictures the dashboard shows

`bundle/icons/` holds `<service id>.png` for each first-party service that has a
picture, and `generic.png` for the rest. The binary compiles them in, so no
browser in the house asks another host for one. `icons.toml` there names each
file's source, commit, path and digest, and its licence, whose text lies in
`licences/`. A picture is a PNG of 16 to 1024 pixels a side and at most 128 KiB.

To add or move one, copy the file unchanged from its source, and write its
`[[picture]]` with the digest `shasum -a 256` prints. A source's commit is
shared by all its pictures, so moving it means copying each that changed.
Where a plugin has no picture whose licence lets it ship with the binary, add a
`[[generic]]` naming its service and why. `registry/bundle.py --offline` checks all but the source;
`registry/bundle.py` reads each file there too (REPO-R121).

### Which repository builds an image

An image names the repository that builds it (REPO-R112), its tag and digest
aside:

| Image | Built in |
| --- | --- |
| `ghcr.io/lemonfiber/lemonfiber` | `lemonfiber/lemonfiber` |
| `ghcr.io/lemonfiber/<id>` | `lemonfiber/lemonfiber-<id>` |
| `ghcr.io/lemonfiber-plugins/<id>` | `lemonfiber-plugins/<id>` |
| `ghcr.io/lemonfiber-plugins/<id>/<service>` | `lemonfiber-plugins/<id>` |

Any other image is an upstream's. So the plugin `caddy` may run two images
lemonfiber builds: `ghcr.io/lemonfiber/caddy`, the upstream rebuilt in
`lemonfiber/lemonfiber-caddy`, and `ghcr.io/lemonfiber-plugins/caddy`, its
adapter, built in its own repository. The same holds for `dashy`, `medusa` and
`door`. The last is an image a plugin's repository builds of an upstream for one of
its services, signed as `nested-image.yml` and tagged at the upstream's release and
the commit. The train writes each image's key naming the repository that builds it,
and a part whose service of its id still runs the image its `Dockerfile` builds
on, rather than the one its origin builds, ships nothing (ARCH-R285).

### The tree, and its digest

A plugin's tree is `plugin.toml`, every file under `config/<service id>/` for
each service the manifest declares, every recording the manifest names (each
`fixture`, wherever it appears), and every file under `conformance/`. Nothing
else is in it, no symbolic link may be, and each service's starting files are
at most 64 files and 1 MiB.

`tree` is the SHA-256 of a listing of those files, one line each: the file's
SHA-256 in lowercase hex, two spaces, its path from the repository root with `/`
between segments, and a line feed. The lines are sorted by the path's UTF-8
bytes, so `config/example-db/` sorts before `config/example/`, because `-` is
0x2d and `/` is 0x2f. A sort by path component gives another digest. The
listing is what `sha256sum` prints for the same files in that order, and
`python3 registry/tree.py <directory>` prints it and the digest for a checkout.

The vector `registry/test_bundle.py` holds the digest to, and any other reader
can be held to, is a repository holding these seven files, each written exactly
as shown, with a final line feed:

| Path | Bytes |
| --- | --- |
| `plugin.toml` | below |
| `config/example/settings.ini` | `[main]` and `port = 8080`, on two lines |
| `config/example-db/init.sql` | `CREATE TABLE seen (id INTEGER);` |
| `recordings/example/catalogue.json` | `{"status": 200}` |
| `recordings/example/unused.json` | `{}` |
| `conformance/media.serve.json` | `{}` |
| `README.md` | `# Example` |

```toml
schema_version = 1

[plugin]
id = "example"

[[service]]
id = "example"

[[service]]
id = "example-db"

[[claim]]
capability = "media.serve"

[[claim.probe]]
id = "catalogue"
fixture = "recordings/example/catalogue.json"
```

Its tree leaves out `README.md`, which is none of the four, and
`recordings/example/unused.json`, which the manifest does not name. The listing
is:

```text
6e174a2633a59381bd17b8119908c22e4e8f01c3674c97c0811d3dcd7d9c0f47  config/example-db/init.sql
275a814ae5de8dc3a28e8de2cd66fc9188651dba5d3fbcd419f6c8781f5c4fe1  config/example/settings.ini
ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356  conformance/media.serve.json
32a4e386817bdf93699b3a1188b9776f2af6a34298df7497a2efdfcc1698829f  plugin.toml
9e80cc1a864b04a50ef8b57bff6c0f51fb4e822becc0482cf95f2bcb07f95c8e  recordings/example/catalogue.json
```

and the tree digest is
`sha256:083641a4cacc0289f6d0acc96e7e1b67b2dafc17b8d5df47265eaaaf5ce35a77`.

### How a pin moves

The release train moves the pin of a plugin that builds an image. When a
first-party plugin's pin pull request merges, its repository dispatches
`bundle-bump.yml` with the merge commit and its own address, and the bump moves
that pin and its copy on one rolling pull request, `release/bundle-pins`. Each
attempt builds on `main` as it is at that attempt, fetched again rather than
taken from the run's checkout, so a move never carries a copy a merge since
replaced. Only
the release App dispatches it, and only against `main`; it refuses a repository
asking to move a pin the bundle holds from another origin, and commits no copy
that is not what its pin names. At schema 2 it refuses to move a plugin that
builds no image: that pin moves by a person's pull request here. A plugin
enters the bundle through a person's pull request, which says what it fills.

### What the `bundle` job refuses

At either schema: a copy no pin names, a pin with no copy, a pinned revision
that is not on its origin's default branch, a copy that differs from what is
fetched from its origin at the pinned revision, and a pinned revision failing
what `plugins` holds a registration to.

At schema 1: a copy whose digest, id or adapter tag is not its pin's, and a
`fills` the copy neither provides nor speaks.

At schema 2, everything the bundle contract's validation names: the stack's
tables and their references to each other, a wiring that is neither a choice
of filler nor a link by name, a copy whose manifest or tree digest is not its
pin's, a file in a copy outside the plugin's tree, an assembled plugin that is
not one service speaking no contract with its claims recorded under
`recordings/<id>/`, an installed plugin whose service of its id does not
replace it or which names an in-process adapter, `[plugin].forms` that are not
exactly the forms holding its profile, a licence that is neither OSI nor, for
lemonfiber's own code and image, `Hippocratic-3.0`, a service without both
`reaches` and `asks_for`, `critical` without the egress guard's shape, a release
on a plugin that builds no image or a built image not tagged at it, a copy
declaring a `[[profile]]`, `[[form]]` or `[[removed]]`, which only the bundle
declares, and an id, published port or proxy hostname taken by two pinned
plugins, the hostnames the proxy's configuration in its copy answers on
included. `registry/proxied.py` reads every starting file of a plugin providing
`proxy.front`: Caddy's JSON configuration (`*.json`) and Traefik's (`*.toml`),
each host by its first label. A hostname is held by the plugin of the services
its route forwards to where every one of them is that plugin's, and by the
proxy's plugin otherwise. What it cannot read with certainty is refused: a file
in any other format, one that does not parse, a placeholder holding anything, a
Traefik file holding `{{`, which Traefik expands as a template; a host with no
such label, a wildcard or pattern among them; a route or router that answers on
hosts it does not name, by a matcher set or an alternative naming no host or by
a negation; a Traefik matcher outside the ones it reads, in the spellings
Traefik's parser accepts, or a rule it cannot read to its end; and an upstream it
cannot name, a Caddy upstream dialled by placeholder or found dynamically, or a
Traefik service that is not a plain load balancer of the same file.

At schema 2, and for a part and an offered plugin alike: an adapter built for
another upstream image than the pinned manifest names, which lemonfiber refuses
to install (`F14-R13`). `registry/fronted.py` reads the tree the adapter's image
was built from, the commit a `main-<12 hex>` tag names or the release's tag, and
refuses the pin where the digest that tree's `plugin.toml` pins the fronted
service by is not the one the pinned manifest does, naming both. The bump
refuses to move a pin to such a revision.

At schema 2, and for a part and an offered plugin alike: an upstream image a
pinned plugin's service runs, any image neither organisation builds and any a
plugin's repository builds of an upstream, whose pinned digest is not an index
carrying both `linux/arm64` and `linux/amd64` (F2-R6). `registry/platforms.py` asks each digest of its registry with an
anonymous pull token, and refuses it naming the image, the digest and why: a
single-platform image, a platform missing, a media type it does not know, or a
registry that cannot be reached, answers an error or limits the rate. Every
request has a timeout and the whole check a budget.

```sh
python3 registry/bundle.py --self-test      # the gate refuses what it should
python3 registry/bundle.py --offline        # the bundle and its copies, nothing fetched
python3 registry/bundle.py                  # every pin, held to its origin
python3 registry/platforms.py --self-test   # the platform check refuses what it should
python3 registry/platforms.py               # every upstream image, asked of its registry
```

## How to register

1. **Have a plugin that passes its own CI.** Copy
   [`template`](https://github.com/lemonfiber-plugins/template), replace
   the service, record your fixtures, and get your own repository green. Nothing
   here can be registered that would not pass there.
2. **Fork this repository and add one file**, `plugins/<your-id>.toml`, carrying
   the fields above — `note` and `[[plugin.key]]` are the optional ones. The id is your plugin's
   `[plugin].id`, and the file is named for it.
3. **Point `revision` at the commit you want read.** Not `main` — the exact
   commit.
4. **Add a row for it to the table in the README**, saying what it gives the
   person who runs it.
5. **Open a pull request.** CI runs before anybody looks (below). If it is red,
   the message names what is wrong and where; fix it and push.
6. **A person reads the diff and the revision it points at**, and merges. That is
   the whole of what being in this list means: a schema that was checked,
   proofs that ran, and a person who read it. It is not a reading of the image.
   A manifest can be read line by line and a container image cannot, which is
   why the image is pinned by digest rather than vouched for.

Updating is the same thing with one line changed. Removing a plugin is deleting
its file; nothing installed stops working, because nothing installed resolves
anything here.

## What CI checks on a registration

Four jobs, and the order is deliberate — the cheap answer about your *entry*
comes before anything is fetched, so a reviewer is never left wondering whether
the problem is the registration or the plugin.

| Job | What it decides |
| --- | --- |
| `entries` | Every entry says what an entry may say: a plugin id that matches its filename, an `https` origin with no credentials, a full commit, no field this registry does not read, and no origin registered twice under two names. Its own rules are self-tested first, so a green run is a run whose gate still refuses things. |
| `harness` | `.github/reader/` is byte-identical to `lemonfiber-plugins/template`'s. A registry holding its own fork of the harness would be a second opinion about what a manifest means, and plugin repositories would go green against a rule this one had dropped. |
| `template` | The template an author starts from, held to those same commands: it validates and proves unmodified, or this repository says so. The byte-diff above answers whether the two harnesses agree; this answers whether the template still passes them. Neither of the other gates asks it — a byte-diff fires on a change to the harness and the template's own CI fires on a commit there, and neither fires when this repository moves to a release that reads the template differently. |
| `plugins` | Each registered revision is fetched, and out of the data in it the lemonfiber this repository targets is asked `lemonfiber plugin claims`: the manifest against the schema, capability vocabulary and extension points that build publishes, every declared reach checked statically, and every probe, proof and contributed check against that plugin's own recorded responses. |

They are asked of the lemonfiber this repository's
[`targets.toml`](../targets.toml) names (`REPO-R56`): a release, fetched by
`.github/reader/reader.py` and checked against its published digest, or, while
no release reads what the bundled plugins declare, a full commit of
lemonfiber's `main`, held to `main` and built from source once into
`.lemonfiber/`. Once that release is published, `targets.toml` names it
instead. While it names a commit, the template is asked of the lemonfiber its
own `targets.toml` names, because it is what a third-party author copies. They
compare that build with the one each plugin's own `targets.toml`
names, reporting a difference rather than refusing on it. A capability in
`[requires]` that build does not offer a plugin is reported by it and not
refused here, as in every plugin repository.

**Nothing from a registered repository is executed.** The manifest,
the recordings and `targets.toml` are copied out of the fetched tree and
everything else is left where it lies; the programs that read them are this
repository's own. lemonfiber draws the same line on an operator's machine, for the same reason: a catalogue that ran a
stranger's script in order to decide whether the stranger's data was acceptable
would be answering the question by doing the thing the question is about.

The proofs run against recordings rather than against a live service, and are
reported as what they are: a claim about what a
plugin declares, which is weaker than a claim about a service that answered.

Run any of it yourself:

```sh
python3 registry/entry.py --self-test   # the gate refuses what it should
python3 registry/entry.py               # every entry, read
python3 registry/check.py               # every registration, held to everything
python3 registry/check.py --only komga  # one of them
python3 registry/check.py --template    # the template, held to the same
```

`check.py` needs `git` and the network, to fetch the release and the registered
revisions, and `cargo` where `targets.toml` names a commit.

## Why the template is not registered here

It is the repository an author copies, and what it installs — Kavita — is there
so that its proofs are proofs rather than because anybody should run it. Putting
it in a list an operator browses for something to install would be offering a
teaching artefact as a thing to use.

It is held to the format all the same, in two places and for two different
reasons. The spec's [`70-operations/plugins.toml`](https://github.com/lemonfiber/spec/blob/main/70-operations/plugins.toml)
registers it for lemonfiber's release process, so a lemonfiber release that
breaks what every author starts from is stopped before it is cut. And the `template` job above runs *these* checks
over it on every change here, because an author's own CI is a copy of these
commands and the template is what they copy: it has to validate and prove
unmodified against them, or the first thing somebody meets is a starting point
that does not pass.

Neither of those is a registration. *Is this good to install* and *does the
thing every author begins with still hold* are different questions, and only the
first of them is what the list in `plugins/` answers.

## What this never becomes

**Not a runtime dependency.** Nothing published here is resolved by
an installed plugin while it runs. The moment it were, every operator's stack
would depend on this repository being reachable.

**Not a service.** No backend, no database, no state beyond the
repository. A catalogue that needed operating would be a second product, and it
would be one this project has said it does not build.

**Not a walled garden.** The curated lane is not the only road: an operator's
own source is held to the same technical terms. This list has one reviewer.

## Licence

`license` in a plugin's manifest is a fact about the upstream service it
configures rather than about anything here. The licence of this repository is in
the [README](../README.md#licence).
