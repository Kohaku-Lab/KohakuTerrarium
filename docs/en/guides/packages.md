---
title: Packages
summary: Installing packs via kt install, the kohaku.yaml manifest, @pkg/ references, and publishing your own pack.
tags:
  - guides
  - package
  - distribution
---

# Packages

This page is for installing creatures, tools and plugins that others made, and for making a package of your own.

A KohakuTerrarium package is a directory with a `kohaku.yaml` manifest. It can contain creatures, terrariums, custom tools, plugins, triggers, I/O modules, procedural skills, controller commands, user slash commands, prompt fragments, framework-hint overrides, and LLM presets. `kt install` puts it under `~/.kohakuterrarium/packages/<name>/` and the `@<name>/path` syntax references anything inside it.

Concept primer: [boundaries](../concepts/boundaries.md). Packages are how the framework makes "share reusable pieces" cheap.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Find and install | **Library** → **Browse** | | `kt marketplace search`, `kt install @<name>` |
| Install from a URL or a folder | **Library** → **Install from source** | | `kt install <url or folder>` |
| See what is installed | **Library** → **Installed** | In full screen (`ctrl+t`): Settings (`alt+5`) → **Packages** | `kt list` |
| Update | **Library** → **Installed** → **Update** | | `kt update <name>`, `kt update --all` |
| Uninstall | **Library** → **Installed** → **Uninstall** | | `kt uninstall <name>` |
| Change the files of a package | **Library** → **Installed** → **Edit files** | | `kt edit @<package>/creatures/<name>` |
| Add another marketplace | **Library** → the gear, **Marketplace sources** | | `kt marketplace add` |

## The official pack: `kt-biome`

The first package most people install is `kt-biome`, the showcase pack containing the creatures `swe`, `researcher` and `general`, the terrariums `swe_team`, `deep_research` and `adaptive_team`, and a handful of plugins and tools.

```bash
kt install @kt-biome
kt run @kt-biome/creatures/swe
```

The `@kt-biome` short form resolves via the marketplace (see below); `kt install https://github.com/Kohaku-Lab/kt-biome.git` still works if you'd rather bypass it.

Study `kt-biome` as a reference when you build your own pack.

## Manifest: `kohaku.yaml`

```yaml
name: my-pack
version: "0.1.0"
description: "My shared agent components"

creatures:
  - name: researcher           # folder at creatures/researcher/

terrariums:
  - name: research_team        # folder at terrariums/research_team/

tools:
  - name: my_tool
    module: my_pack.tools.my_tool
    class: MyTool

plugins:
  - name: my_guard
    module: my_pack.plugins.my_guard
    class: MyGuard

io:
  - name: mail_input
    module: my_pack.io.mail
    class: MailInput

triggers:
  - name: webhook
    module: my_pack.triggers.webhook
    class: WebhookTrigger

skills:
  - name: repo-surgery
    path: skills/repo-surgery
    description: Shared repo surgery workflow

commands:
  - name: handoff
    module: my_pack.commands.handoff
    class: HandoffCommand

user_commands:
  - name: deploy
    module: my_pack.user_commands.deploy
    class: DeployCommand

prompts:
  - name: house-rules
    path: prompts/house-rules.md

framework_hints:
  framework.execution_model: |
    Use background work aggressively, but never duplicate it.

llm_presets:
  - name: my-custom-model
    provider: openrouter
    model: qwen/qwen3-8b
    max_context: 40960

python_dependencies:
  - httpx>=0.27
  - pymupdf>=1.24
```

Folder layout:

```
my-pack/
  kohaku.yaml
  creatures/researcher/config.yaml
  terrariums/research_team/terrarium.yaml
  prompts/house-rules.md
  skills/repo-surgery/SKILL.md
  my_pack/                     # your Python code; imported from here, no pip install
    tools/my_tool.py
    plugins/my_guard.py
    io/mail.py
    triggers/webhook.py
    commands/handoff.py
    user_commands/deploy.py
```

Python modules resolve by dotted path (`my_pack.tools.my_tool:MyTool`). Configs resolve via `@my-pack/creatures/researcher`.

A creature, of this package or of another one, uses what the manifest lists by its `name`
with `type: package`:

```yaml
# creatures/researcher/config.yaml
tools:
  - name: my_tool
    type: package
plugins:
  - name: my_guard
    type: package
    options:
      limit: 5
```

What a change needs: a config counts from the next session with that creature. Python code
and `kohaku.yaml` count from the next start of KT's process: with `kt run` the next command;
for a server `kt serve restart`; when the creatures have a process of their own also
Settings → **Creature runtime** → **Restart the creatures**.

Without `creatures:` or `terrariums:` in the manifest, every folder below `creatures/` and
`terrariums/` counts.

[Your first package](../tutorials/first-package.md) goes through all of it once;
`kt extension new <name>` writes that package for you. In the page,
[Studio makes a package](../tutorials/first-package-in-studio.md) of what you built there. A
folder copied by hand out of your project does not work elsewhere: its configs say `@/…`,
which is the project of whoever runs them. `kt install` warns of that.

`python_dependencies` (plus a `requirements.txt`, if present) are
installed by `kt install` via `sys.executable -m pip`, i.e. into the
same environment KohakuTerrarium runs in. In a launcher-managed
install (the desktop app) whose interpreter site-packages is
read-only or part of a macOS app, they go into KohakuTerrarium's own per-ABI prefix
(`runtime/package-deps/<abi>` under the config directory) instead,
constrained to the versions the running release already ships. Pass
`--no-deps` to skip them; a failed dependency install raises a
`PackageError` instead of being downgraded to a warning.

When a KT that brings its own Python comes with a newer one, it installs these
libraries again at its first start, for every package that was not installed with
`--no-deps`. Without a network it starts without them, says so, and tries again at the next start;
`kt doctor` tries at once.

### Further manifest slots

Beyond `tools`, `plugins`, and `llm_presets`, a package can contribute:

- `io:`: package-resolved input/output module classes
- `chat_apps:`: chat apps through which a Gems is reached ([Custom modules](custom-modules.md#chat-apps))
- `stickers:`: [sticker packs](stickers.md#a-pack-of-your-own), as `name` and the `path` of the folder
- `triggers:`: package-resolved trigger classes
- `skills:`: procedural skill bundles (`SKILL.md`) discoverable by creatures
- `commands:`: controller `##name##` commands
- `user_commands:`: slash commands the human can type
- `prompts:` / `templates:`: reusable Jinja include fragments for prompts
- `framework_hints:`: package-level overrides for the built-in framework-hint prose

Collision policy is intentionally mixed:

- tools/plugins/io/triggers/user commands/controller commands use a shared name
  namespace and collisions are treated as errors or explicit overrides,
- procedural skills are the exception: they are last-wins, with narrower scope
  (project/user/creature) overriding package-shipped copies.

### Dashboard UI (`ui:`)

A package can add settings sections, tabs, rail groups, plugin side panels
and in-chat tool / trigger renderers to the web dashboard. Every
contribution names its owner module, and its components talk to that owner
with `useOwner()`. See [UI extensions](ui-extensions.md) for the schema;
`kt extension new <name> --ui` scaffolds a working example.

### Custom LLM backends (`llm_backends:`)

A package can add a new backend type, a transport for talking to a model,
next to the built-in `openai`, `anthropic`, `codex`, … types:

```yaml
llm_backends:
  - name: my-transport              # becomes a valid backend_type
    module: my_pack.provider
    class: MyProvider
    display_name: My transport      # optional, shown in Settings
    description: One line for the settings page.
    credentials: api_key            # api_key (default) | external | none
    subscription: false             # optional: a flat plan pays (default: only with external)
    model_discovery: true           # optional, exposes the catalog hook below

llm_presets:
  - name: my-model
    provider: my-transport          # the backend name above
    model: real-model-id
    max_context: 200000
```

The class subclasses `kohakuterrarium.llm.base.BaseLLMProvider` and adds one
classmethod that builds it from a resolved profile:

```python
from kohakuterrarium.llm.base import BaseLLMProvider, LLMConfig
from kohakuterrarium.llm.discovery import DiscoveredModel


class MyProvider(BaseLLMProvider):
    @classmethod
    def from_profile(cls, profile):
        return cls(LLMConfig(model=profile.model))

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        yield "..."

    @classmethod
    async def discover_models(cls, backend) -> list[DiscoveredModel]:
        rows = await fetch_catalog(backend)  # your transport and credentials
        return [DiscoveredModel(id=row["id"], name=row.get("name", "")) for row in rows]

    @classmethod
    def doctor(cls) -> str:          # optional: shown by `kt doctor --llm my-transport/my-model`
        return "ready"
```

- Every path that builds a model uses it: `kt run`, YAML configs, Settings,
  `/model` switching, the compaction model and sub-agents.
- The installed package adds a provider record with the same name. It is not
  written to your `llm_profiles.yaml`, and it goes away when the package is
  uninstalled.
- `creature_class: "module:Class"` (or a bare class name in `module`) binds the
  backend to an external creature class: selecting one of its models builds that
  creature, and the backend is never used as a model. `class` is then optional.
  Two optional flags of a bound entry restrict model selection:
  `exclusive_models: true` (only creatures of that class may select its
  models) and `locked_creature: true` (creatures of that class may select only
  its models). See [External creatures](external-creatures.md).
- `credentials: external` (or `none`) means the backend handles its own
  sign-in: KohakuTerrarium never asks for, stores or checks an API key for
  it, and `kt login <name>` only prints a notice.
- An error may say what it is in an attribute `refusal`, a dict. The chat, the
  terminal and the first run then show a heading and what helps, in the
  language of the user:

  ```python
  error = LLMNotConfiguredError("my-program is not signed in")
  error.refusal = {"kind": "sign_in", "command": "my-program login"}
  raise error
  ```

  `kind` is `sign_in` (with the `command` to run in a terminal), `program` (it is
  missing, too old or does not start), `credit`, `limit`, `model` or another
  kind of `kohakuterrarium.utils.refusal.OF_A_MODEL`. `said` holds the
  words of the service, `note` those of the package. An error without it is judged by
  its `status_code` and its text. When a limit comes back is read from
  `error.body = {"error": {"type": "usage_limit_reached", "resets_at": 1790000000}}`.
- An attribute `error_class`, one of `kohakuterrarium.llm.recovery.errors.ErrorClass`,
  says what KT does after the error, whatever its text is: with `SERVER` or
  `RATE_LIMIT` the creature [waits for the service](models-and-keys.md#when-the-model-does-not-answer)
  and asks again. Do not wait long in the provider itself; nobody sees that.
- Listing installed backend types reads the manifest. Requesting a model catalog
  loads the provider class and calls the optional async hook with its configured
  `LLMBackend`. It needs no chat instance. Return stable inference IDs and any
  known `max_context`, `max_output`, modalities, and reasoning levels. An empty
  list represents a successful query with zero models. Raise an exception if
  the catalog could not be read. Packages that omit the hook can use static presets.
- A `DiscoveredModel` may also carry `preset=`, a dict of suggested preset
  fields: `variation_groups`, `reasoning_effort`, `service_tier`,
  `max_context`, `max_output`, `context_window`, `temperature`, `extra_body`,
  `provider_native_tools`. When the user saves a model from the catalog,
  these fields win over what KT infers (the nearest same-family preset of the
  backend, or the reported reasoning levels). They go through the same checks
  as a user preset; an invalid suggestion is dropped with a logged warning and
  the inferred draft is used. Other keys are ignored.

  ```python
  DiscoveredModel(
      id="real-model-2",
      max_context=400000,
      reasoning_levels=("low", "high"),
      preset={
          "reasoning_effort": "high",
          "variation_groups": {
              "reasoning": {
                  "low": {"extra_body.effort": "low"},
                  "high": {"extra_body.effort": "high"},
              }
          },
      },
  )
  ```
- A name equal to a built-in backend type is ignored. Two packages declaring
  the same name is an error.

## Install modes

### Marketplace spec (`@name`)

```bash
kt install @kt-biome              # newest non-yanked version
kt install @kt-biome@v1.2.0       # explicit version pin
kt install @myfork/kt-biome       # name restricted to a specific source
```

The `@`-prefix form resolves through the marketplace ([see below](#the-marketplace-and-name-resolution)) to a git URL, then clones into `~/.kohakuterrarium/packages/<name>/` the same way `kt install <git-url>` does. **Editable mode is unsupported for `@` specs**: clone first, then install with `-e`.

### Git URL (clone)

```bash
kt install https://github.com/you/my-pack.git
```

Clones into `~/.kohakuterrarium/packages/my-pack/`. Update with `kt update my-pack`.

### Local path (copy)

```bash
kt install ./my-pack
```

Copies the folder in. Update by re-running `kt install` or editing the copy directly.

### Local path (editable)

```bash
kt install ./my-pack -e
```

Writes `~/.kohakuterrarium/packages/my-pack.link` pointing at the source directory. Edits in the source are visible immediately, with no re-install needed. Great for iterating during development.

### Uninstall

```bash
kt uninstall my-pack
```

## Resolving `@pkg/path`

`@my-pack/creatures/researcher` →

- If `my-pack.link` exists: follow the pointer.
- Else: `~/.kohakuterrarium/packages/my-pack/creatures/researcher/`.

`@pkg/...` references resolve at the config-loading chokepoints, so
every consumer accepts them uniformly: `kt run`, `kt edit`,
`kt update`, `base_config:` inheritance, recipes, and the programmatic
loaders: `Agent.build(...)`, `engine.add_creature(...)`,
`Terrarium.from_recipe(...)`, `compose.agent(...)`,
`Studio.sessions.start_creature(...)`. A reference to an uninstalled
package raises `kt.errors.PackageNotInstalledError` (naming the
package and the `kt install` hint); a path that leaves the package raises
`kt.errors.PackageRefError`. `@/creatures/x`, without a package name, is
a creature of your own project, the one Studio edits.

## Programmatic API: `kohakuterrarium.packages`

Everything `kt install` / `kt list` do is importable from
`kohakuterrarium.packages`, a lazy facade, so importing it doesn't
drag in the marketplace / installer stack until you touch those names.

```python
from kohakuterrarium import packages

# Idempotent install; the right call at the top of a batch script.
# Returns the package name; if a package with that name is already
# installed it returns immediately (no version check, even for pins).
packages.ensure("@kt-biome")

# Explicit installs (marketplace spec / git URL / local dir):
packages.install_package_spec("@kt-biome@v1.2.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.install_package("./my-pack", editable=True)

packages.update_package("my-pack")        # re-resolve or fast-forward; refuses explicit pins
packages.uninstall_package("my-pack")

# Resolution and enumeration:
path = packages.resolve_package_path("@kt-biome/creatures/swe")
packages.is_package_ref("@kt-biome/creatures/swe")   # True
packages.packages_dir()                   # honours KT_CONFIG_DIR
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

Dependency policy: the install functions take `deps="auto" | "never"`
(`"auto"` is the default and runs `sys.executable -m pip`; `"never"`
skips Python deps, the `--no-deps` equivalent). A launcher-managed
install whose interpreter site-packages is read-only or part of a macOS app installs into a
private per-ABI prefix instead, constrained to the versions the
release ships. Failures raise typed errors from the `PackageError`
family (`PackageRefError`, `PackageNotInstalledError`,
`PackagePathNotFoundError`), re-exported from the facade for
convenience.

`packages.ensure(spec)` only guarantees *presence*, not version: to
force a specific version onto an existing install, call
`install_package_spec("@pkg@vX.Y.Z")`.

The full symbol list (manifest-slot resolvers, package-root lookups)
is in the [Python API reference](../reference/python.md#packages).

## The marketplace and `@name` resolution

[TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) is the public marketplace for KohakuTerrarium packages.  It's a public GitHub repo containing one YAML file (`registry.yaml`) plus a per-package entry directory.  `kt install @<name>` reads that file to resolve the name to a git URL, then installs normally.

The framework fetches and caches the index at `~/.kohakuterrarium/marketplace/cache.json` with a 1-hour TTL (ETag-revalidated against upstream).  Cold-cache offline = clear error.  Warm-cache offline = silent fallback to cached data with a warning log.

### CLI verbs

```bash
kt marketplace            # alias for `list`: show configured sources
kt marketplace list
kt marketplace refresh    # force cache bust + re-fetch
kt marketplace search [query] [--tag <t>] [--author <a>] [--json]
kt marketplace info @<name>

kt marketplace add <url> [--alias <name>]   # add a custom source
kt marketplace remove <url-or-alias>
kt marketplace reset                         # restore the default-only source list
```

### Spec syntax

| Form | Resolves to |
|---|---|
| `@kt-biome` | Newest non-yanked version of `kt-biome` from the first source that lists it, one whose author names your KohakuTerrarium first; when none does, the newest is installed with a note |
| `@kt-biome@v1.2.0` | Exact version pin (yanked versions allowed for reproducibility) |
| `@myfork/kt-biome` | `kt-biome` restricted to the source aliased `myfork` |

### Configuring sources

The default source list is just TerrariumMarket.  Add a fork or your own server:

```bash
kt marketplace add https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml --alias myfork
```

Sources are merged in lookup order; the first occurrence of a name wins (shadowing is logged).  Settings persist under `~/.kohakuterrarium/marketplace-sources.json`.

Env-var overrides (one-shot, no settings file write):

```bash
KT_MARKETPLACE_SOURCES=https://a.test/r.yaml,https://b.test/r.yaml kt marketplace search
KT_MARKETPLACE_CACHE_TTL=0 kt marketplace search   # bypass cache for this call
```

### Browsing from the app

The **Library** page of the web interface and the desktop app has **Browse** (the marketplace, with Install buttons), **Installed** (your packages, with Update and Uninstall) and **Modules** (what the packages bring). The same `@<name>` install flow runs in the background, so `kt install @kt-biome` from the CLI and clicking Install in the app land on the same code path.

## Discovery commands

```bash
kt list                         # installed packages + local creatures
kt info path/or/@pkg/creature   # details of one config
kt extension list               # all tools/plugins/presets from all packages
kt extension info my-pack       # package metadata + what it ships
kt marketplace                  # configured marketplace sources
kt marketplace search           # browse the marketplace (all packages)
kt marketplace search biome     # substring + tag filter
kt marketplace info @kt-biome   # detail view for a marketplace entry
```

`kt extension list` is the easiest way to see what's installed locally; `kt marketplace search` is the equivalent for what's available to install.

## Editing installed configs

```bash
kt edit @my-pack/creatures/researcher
```

Opens `config.yaml` in `$EDITOR` (falls back to `$VISUAL`, then `nano`; Notepad on Windows). For editable installs this edits the source; for regular installs it edits the copy under `~/.kohakuterrarium/packages/`.

## Publishing

1. Push the repo to git (GitHub, GitLab, self-hosted: anything `git clone` handles).
2. Tag a version: `git tag v0.1.0 && git push --tags`.
3. Bump `version:` in `kohaku.yaml` for each release.
4. **Optional but recommended**: list your package on TerrariumMarket so users can install with `kt install @your-package`.  Open a PR adding `entries/<your-package>/entry.yaml` + `entries/<your-package>/README.md` to [Kohaku-Lab/TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket); CI validates the schema + tag existence; a maintainer merges.  See [the contributing guide](https://github.com/Kohaku-Lab/TerrariumMarket/blob/main/CONTRIBUTING.md) for the walkthrough.
5. Otherwise, just share the URL: `kt install https://your/repo.git`.

Listing on TerrariumMarket is **not required**: packages are still just git repos with a `kohaku.yaml`, and the direct-URL install path is unchanged.  The marketplace is a discovery layer over that, not a replacement.

### Versioning

Keep `version:` in sync with git tags. `kt update` re-resolves a marketplace package to its newest version whose author names your KohakuTerrarium (or, when none does, to the newest one, and says so) and swaps it in transactionally; a plain git clone is fast-forwarded. A package installed with an explicit version (`kt install @pkg@v1.2.0`) stays at it, and `kt update` says so; move it by installing again:

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## Extension discovery at runtime

When the framework loads a creature, the loader looks up tool/plugin names first in the creature's local config, then in installed packages' manifests. Package-declared tools are surfaced through `type: package` in config:

```yaml
tools:
  - name: my_tool
    type: package          # resolved through the `tools:` list in kohaku.yaml
```

The same goes for I/O and triggers that a package declares:

```yaml
input:
  type: package
  name: mail_input

triggers:
  - type: package
    name: webhook
```

Prompt fragments are resolved from Jinja includes:

```md
{% include "house-rules" %}
```

and controller/user commands are discovered from the package manifest rather
than the creature folder.

This lets a creature inside one package reference extensions declared in another, as long as both are installed.

## Troubleshooting

- **`@my-pack/...` fails to resolve.** `kt list` to confirm the package is installed. For editable installs, check the `.link` file points at an existing directory.
- **`kt update my-pack` says "skipped".** Editable and non-git packages can't be updated through `kt update`. Edit the source (editable) or reinstall (copy).
- **`kt update` refuses with "installed at pinned version".** You asked for that exact version at install time. Run `kt install @my-pack@<newversion>`, or `kt install @my-pack` for the newest.
- **"has no such repository, or it is private".** Check the address. For a private one, sign in to Git on the computer that runs KT, for example with `gh auth login`. In a terminal Git may ask for the login; for the page and the app it never waits for one.
- **`kt update` refuses with "local modifications".** Something (often a Studio editor) changed files inside the installed package. Commit or discard them, or reinstall.
- **`python_dependencies` didn't install.** Confirm `kt install` had permission to install packages in the current environment (use a virtualenv or `pip install --user`). In a launcher-managed install the dependencies go to `runtime/package-deps/<abi>` under the config directory when the interpreter's site-packages is read-only or part of a macOS app; make sure that config directory is writable. A package that needs a different version of a library the release ships fails with a `PackageError` naming the conflict.
- **Package tool shadows a builtin.** An entry without `type: package` is the built-in tool. Add `type: package`, or rename your tool.

## See also

- [Creatures](creatures.md): packaging a creature.
- [Custom Modules](custom-modules.md): writing tools/plugins to ship.
- [Reference / CLI](../reference/cli.md): `kt install`, `kt list`, `kt extension`.
- [Reference / Python API](../reference/python.md#packages): the `kohakuterrarium.packages` facade.
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome): reference package.
