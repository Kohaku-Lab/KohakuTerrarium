---
title: Packages
summary: "Install creatures, tools and plugins that others made, keep them up to date, and make, check and share a package of your own."
tags:
  - guides
  - package
  - distribution
---

# Packages

Install creatures, teams, tools, plugins and parts of the page that others made, with one click in the **Library** or one command, and share your own the same way.

A KohakuTerrarium package is a directory with a `kohaku.yaml` manifest. It can contain creatures, terrariums, custom tools, plugins, sub-agents, triggers, I/O modules, procedural skills, controller commands, user slash commands, prompt fragments, framework-hint overrides, LLM presets and services, voice services, chat apps, stickers, kinds of lasting work and parts of the page. `kt install` puts it under `~/.kohakuterrarium/packages/<name>/` and the `@<name>/path` syntax references anything inside it.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Find and install | **Library** → **Browse** | | `kt marketplace search`, `kt install @<name>` |
| Install from an address, a folder or a zip file | **Library** → **Install from source** | | `kt install <address, folder or zip>` |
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

The packaged versions of KohakuTerrarium bring a `kt-biome` with them. As long as you change nothing in it, an
update of KohakuTerrarium brings it to the version inside the new release at its first start, and going back
brings one that the older version can read. A copy you changed, linked or cloned stays as it is; **Library →
Installed** then says that a newer one is there, and `kt update kt-biome` fetches it.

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

subagents:
  - name: mapper               # a SubAgentConfig in the module
    module: my_pack.subagents.mapper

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

packages:                       # other packages this one needs
  - "@kt-biome"
  - name: pots                  # when the address is not called like the package
    from: https://github.com/you/pottery.git
```

Folder layout:

```
my-pack/
  kohaku.yaml
  creatures/researcher/config.yaml
  terrariums/research_team/terrarium.yaml
  prompts/house-rules.md
  skills/repo-surgery/SKILL.md
  module_words/de.json         # what options are called in German
  my_pack/                     # your Python code; imported from here, no pip install
    tools/my_tool.py
    plugins/my_guard.py
    io/mail.py
    triggers/webhook.py
    commands/handoff.py
    user_commands/deploy.py
```

A plugin that your package had and has no more stays in the manifest for the configs that
name it: `replaced_by: <the plugin to use now>` on its entry. Such a creature starts, the
user reads what to use, and no list offers the old one. When no plugin takes its place,
write `gone: true` instead; the user then reads the `description` of the entry, in their
language where `description_i18n` has it:

```yaml
# kohaku.yaml
plugins:
  - name: old_jar
    module: my_pack.plugins.old_jar     # what the configs name
    class: OldJarPlugin
    gone: true
    description: "The jar closes by itself now."
```

If the plugin held a creature back, name the options that did under `limits`, each with
the `plugin.option` that does so now, or with nothing: `limits: {max_flies: feeder.flies}`.
For an option with steps, name the step that holds too: `budget.turn_budget.hard`.
Who has set one of them, in a config, in a saved session or as a default in Settings, keeps
the limit: KohakuTerrarium sets it at its new place for the creature, says so first of all
with the line to write, and changes no file. What the user set there goes before. Where the
limit has no new place, the user reads that it does not hold any more.

Under `limit_options` you can name two options that went with the limit: `soft`, the share of
it at which the user was reminded (0.8 when you name none), and `stops`, which was false when
the limit only reminded: `limit_options: {soft: warn_at, stops: stop_at_limit}`.

Under `description_i18n` a `description`, of the package or of one entry, is said in other
languages; the page and ktui show the one of the user:

```yaml
creatures:
  - name: researcher
    description: Looks things up and names its sources
    description_i18n:
      zh-TW: 查資料並附上來源
      de: Schlägt nach und nennt Quellen
```

Python modules resolve by dotted path (`my_pack.tools.my_tool:MyTool`). Configs resolve via `@my-pack/creatures/researcher`.

A creature, of this package or of another one, uses what the manifest lists by its `name`
with `type: package`:

<!-- kt-docs: not run: a package of your own -->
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

What a change of your own needs: a config counts from the next session with that creature. Python code
and `kohaku.yaml` count from the next start of KT's process: with `kt run` the next command;
for a server `kt serve restart`; for the creatures alone Settings → **Behaviour** →
**Restart the creatures**.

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
constrained to the versions the running release already ships. Pass `--no-deps` to skip them. When a library cannot be installed, the package itself is
in place all the same: `kt install` says what is missing and ends with code 1, the page
shows it at the package, and **Install them** (or `kt update <name>`) tries again. In
Python the error is `PackageLibrariesError`.

`kt update` and **Update** also bring these libraries to the newest version that the package
accepts, when the package itself is the newest already. The libraries KohakuTerrarium needs
itself stay as they are, and so do those of a `requirements.txt` that gives options to pip, such
as an index of its own. Without a network the update goes through all the same and says so.

Some libraries KT can never have for a package: one that the package wants outside the range
KT itself works with, and in the app on a phone every library in a version other than the
app's, because nothing can be installed there. Then `kt install` and `kt update` change nothing:
they name the library, both versions and what helps, and an installed version of the package goes on
working. In Python the error is `LibraryVersionError`.

When a KT that brings its own Python comes with a newer one, it installs these
libraries again at its first start, for every package that was not installed with
`--no-deps`. Without a network it starts without them, says so, and tries again at the next start;
`kt doctor` tries at once.

### Options in other languages

What the options of your plugins and tools are called, and what they do, is said in English by
the `label` and `doc` of [`option_schema()`](plugins.md#settings-of-a-plugin) of a plugin and
`runtime_option_schema()` of a tool. Other languages stand in a folder `module_words` beside
`kohaku.yaml`, one file each: `zh-TW.json`, `zh-CN.json`, `ja.json`, `ko.json`, `de.json`.

<!-- kt-docs: not run: a package of your own -->
```json
{
  "settings.moduleInfo.plugin.my_guard.limit.label": "Grenze",
  "settings.moduleInfo.plugin.my_guard.limit.doc": "So viele Aufrufe sind erlaubt.",
  "settings.moduleInfo.plugin.my_guard.mode.value.block": "Zurückhalten",
  "settings.moduleField.agent_names.label": "Nur für diese Kreaturen"
}
```

| Key | Says |
|-----|------|
| `settings.moduleInfo.<type>.<name>` | what the module does, when the manifest has no `description_i18n` for it |
| `settings.moduleInfo.<type>.<name>.<option>.label` | what an option is called; `.doc` explains it, `.placeholder` stands in its empty field |
| `settings.moduleInfo.<type>.<name>.<option>.value.<value>` | what one of its `values` is called |
| `settings.moduleField.<option>.label`, `.doc`, `.placeholder` | the same for an option that several modules of the package have |
| `settings.moduleValue.<value>` | the same for a value |

`<type>` is `plugin`, `tool`, `native_tool` (a tool that the model's service runs) or `subagent`. The page,
Studio, ktui and `/module` show these texts. What a file does not say is shown in English; a file that
cannot be read counts as not there. `kt validate` names keys that fit no module, option or value.
KohakuTerrarium 2.x does not read the folder.

### Other packages it needs

A creature may build on one of another package (`base_config: "@kt-biome/creatures/swe"`)
or use its tools. Name such a package under `packages:`: what `kt install` takes, or `name`
and `from`. It is then installed along with yours, if it is not there yet, and a creature
that starts without it names the command that installs it. What the configs use without
naming it here is told at the install. Studio writes the list when it makes a package.

### Further manifest slots

Beyond `tools`, `plugins`, and `llm_presets`, a package can contribute:

- `io:`: package-resolved input/output module classes
- `chat_apps:`: chat apps through which a Gems is reached ([Custom modules](custom-modules.md#chat-apps))
- `voice_services:`: services that hear what the user says or read aloud ([Custom modules](custom-modules.md#voice-services))
- `stickers:`: [sticker packs](stickers.md#a-pack-of-your-own), as `name` and the `path` of the folder
- `triggers:`: package-resolved trigger classes
- `subagents:`: ready sub-agents, each a `SubAgentConfig` in a module
- `drive_registrations:`: a kind of lasting work of your own, as `name`, `kind`, `module` and `class` ([Drives in Python](programmatic-drive.md)). `kt validate` checks it; a program that builds its engine passes an instance of the class
- `llm_backends:`: [a way to talk to a model](#custom-llm-backends-llm_backends)
- `ui:`: [parts of the page](#dashboard-ui-ui)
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
    plan_windows: true              # optional, tells what is left of the subscription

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
- While nothing has been answered for 20 seconds, the chat says what is known of the
  service. A provider may tell it from inside `_stream_chat`; without it the time
  counts from the call:

  ```python
  from kohakuterrarium.llm.stream.signs import Sign, tell_sign

  tell_sign(Sign.SENT)    # the service has the request
  tell_sign(Sign.WORKS)   # a sign of life
  tell_sign(Sign.THINKS)  # the model thinks
  ```

  An [external creature](external-creatures.md#host-services) tells it the same way from
  inside `run_turn`.
- An error may say what it is in an attribute `refusal`, a dict. The chat, the
  terminal and the first run then show a heading and what helps, in the
  language of the user:

  ```python
  from kohakuterrarium.errors import LLMNotConfiguredError

  def not_signed_in():
      error = LLMNotConfiguredError("my-program is not signed in")
      error.refusal = {"kind": "sign_in", "command": "my-program login"}
      return error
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
  known `max_context`, `max_output`, modalities, and reasoning levels. Where a program on the
  computer makes the list, its name and version in `listed_by` stand beside it. An empty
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
- With `plan_windows: true` the row of the provider in Settings, `/usage`, `kt usage` and a creature that
  is asked show what is left of the user's subscription, as windows:

  ```python
  from kohakuterrarium.llm import plan_windows

  window = {
      "name": "",               # what it holds for; empty: everything
      "minutes": 300,           # its length; optional
      "used_percent": 41,
      "resets_at": 1790000000,  # seconds since 1970; optional
  }
  plan_windows.keep("my-transport", [window])  # blocking; from what came along with an answer

  @classmethod
  async def plan_windows(cls, backend):        # optional: asks the service when somebody looks
      return [window]
  ```

  `keep` replaces what was there, and with `whole=False` only the windows it names. The figures
  lie in the KT folder, are shown with the time of the answer, and go when their window starts
  over. A third argument marks the sign-in they belong to: `plan_windows.kept("my-transport", mark)`
  gives them back for that one only, for a class method that finds out who is signed in now. Without the
  class method KT shows what `keep` was given. Return an empty list when nothing is known, and
  raise when the service does not answer. The module is there from KT 3.0.3 on; an older KT ignores
  the flag.
- A name equal to a built-in backend type is ignored. Two packages declaring
  the same name is an error.

## Install modes

### Marketplace spec (`@name`)

```bash
kt install @kt-biome              # newest non-yanked version
kt install @kt-biome@v4.1.0       # explicit version pin
kt install @myfork/kt-biome       # name restricted to a specific source
```

The `@`-prefix form resolves through the marketplace ([see below](#the-marketplace-and-name-resolution)) to a git URL, then clones into `~/.kohakuterrarium/packages/<name>/` the same way `kt install <git-url>` does. **Editable mode is unsupported for `@` specs**: clone first, then install with `-e`.

### Git address (clone)

```bash
kt install https://github.com/you/my-pack.git
kt install git@github.com:you/my-pack.git
kt install https://github.com/you/my-pack.git@v0.2.0   # a tag, a branch or a commit
```

Clones into `~/.kohakuterrarium/packages/my-pack/`. Update with `kt update my-pack`; one
installed with a version stays at it. When the repository has another name than its
`kohaku.yaml` says, both names work in `@name/…`.

### Local path (copy)

```bash
kt install ./my-pack
```

Copies the folder in. Install it again to get its changes.

### Zip file

```bash
kt install ./my-pack.zip
kt install https://github.com/you/my-pack/archive/refs/tags/v0.2.0.zip
```

Installs the package in the file, whether it lies at the top or in a folder. In the page,
**Choose a zip file…** takes one from the device you sit at.

### Local path (editable)

```bash
kt install ./my-pack -e
```

Writes `~/.kohakuterrarium/packages/my-pack.link` pointing at the source directory. Edits in the source are visible immediately, with no re-install needed. Great for iterating during development.

### When something newer is there

Once a day at most, while KT runs, it asks whether your packages are behind: the marketplace for its
own, the repository for one from a git address. A new version of KT asks at its first start. Opening the
**Library**, or **Packages** in the settings of ktui, asks too when the last answer is more than an hour old. Without an
answer nothing is said, and nothing is installed by itself. **Settings → Version and updates → Automatic updates →
Never look for one by itself** ends the daily look; the Library and `kt doctor` still ask when you open or run them.
A package that is behind shows it where you meet it:

- The first page: one line with the names of all of them and **Update all**. **Not now** puts it away until
  something else is newer. ktui, `kt run` and `kt resume` name them once a day; `kt update --all` updates them.
- **Library** → **Installed**: "0.4.8 is available" in its row, with **Update** beside it.
- The list of models of a chat and **Settings** → **Models**, at a provider that comes from the
  package. When it cannot show the provider's own list of models yet, the line says that a
  newer version may bring it.
- `kt list` and `kt doctor`, with the command that brings it; **Settings** → **Packages** in ktui.

`kt list` asks nobody and says what is known. For a linked folder (`-e`) KT names the version that is
out and offers no update, for the folder is yours. One you installed at an exact version says it too;
**Update** in its row then takes the newest one.

#### When a running KT uses the new version

A package that is new needs nothing: its creatures start at once. After an update, creatures that run
still have the former Python code. When nothing has been loaded of what changed, that is all. Else KT
restarts the creatures by itself, once nothing would be lost by it. Their sessions come back in about two
seconds, timers go on where they were, and the page stays open. It does not matter how the update came: from the page, by a
[Gems](gems.md), or by `kt update` in a terminal beside the server. Several updates make one restart.

KT waits for what such a restart would end:

- a turn, a background command, a message that waits;
- a terminal you have open, also when nothing runs in it, and a `!` command;
- a creature's browser, and programs it has open on a computer (a phone keeps its apps open);
- an MCP server that a tool of it was used on: it may remember something;
- a session that is not saved, and a time of a schedule within the next minute.
- something KT is setting up, such as a model that is being connected.

Meanwhile a line in the **Library** names what it waits for, and **Now** beside it does not wait. A
creature that was at work then goes on afterwards. Settings → **Behaviour** → **Restart the creatures**
names the same things.

Other cases:

- **Creatures in the server itself** (`node.process` is `same`): the same, for all accounts together. A
  Python library in a newer version is used after the next start of KT; the line says so.
- **The app on an Android phone** does not restart the creatures by itself: the line has **Now**.
- **A KT in a terminal** (ktui, `kt run`) is never restarted by itself. Settings → **Packages** in ktui
  says of which package the former code still runs.
- **Another machine** goes on with the former code until KT starts there again; the update says so.
- **A linked folder** (`-e`) is yours: your changes count as said [above](#manifest-kohakuyaml).

### After an update of KT

A package that names an older KT in `framework:` still loads. Now and then an old package uses a
part that this KT has no more. Its creature starts without that tool, plugin or trigger, and the
session, ktui and `kt run` say which package and version it is, what it uses and what took its
place. When a newer version is there, the update is beside it: **Update my-pack** in the page, the
command in the terminal. For a package of your own,
[From 2.2 to 3.0](from-2-to-3.md) says what to change.

Without a network an update fails and says who cannot be reached; what is installed goes on working.

### Files you changed

**An update keeps them.** A file that the new version did not change stays as you left it. When
both changed it, the new version counts, and yours goes to
`~/.kohakuterrarium/package-changes/<package>/<time>/`; the update names the folder. The same
holds when you install over the package, and files you changed are kept there after an
uninstall as well.

### Uninstall

```bash
kt uninstall my-pack
```

Creatures of the package that run go on until their session ends. The packages it brought
along stay.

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

<!-- kt-docs: not run: installs from the network -->
```python
from kohakuterrarium import packages

# Idempotent install; the right call at the top of a batch script.
# Returns the package name; if a package with that name is already
# installed it returns immediately (no version check, even for pins).
packages.ensure("@kt-biome")

# Explicit installs (marketplace spec / git address / folder / zip file):
packages.install_package_spec("@kt-biome@v4.1.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.update_package("my-pack")        # re-resolve or fast-forward; refuses explicit pins
packages.install_package("./my-pack", editable=True)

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

The framework fetches and caches the index at `~/.kohakuterrarium/marketplace/cache.json` with a 1-hour TTL (ETag-revalidated against upstream). An install or an update asks again when the list is more than a minute old.  Cold-cache offline = clear error.  Warm-cache offline = silent fallback to cached data with a warning log.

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
| `@kt-biome@v4.1.0` | Exact version pin, with or without the `v` (yanked versions allowed for reproducibility) |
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

The **Library** page of the web interface and the desktop app has **Browse** (the marketplace, with Install buttons and what KT recommends first), **Installed** (your packages, with Update and Uninstall) and **Modules** (what the packages bring). The same `@<name>` install flow runs in the background, so `kt install @kt-biome` from the CLI and clicking Install in the app land on the same code path.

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

## Checking a package

`kt validate` checks a whole package before anybody installs it: that `kohaku.yaml` can be
read, that each part it lists loads and is what it should be, and that every creature and recipe
can be built. It asks no model and needs no key.

```bash
kt validate              # the package in this folder
kt validate ./my-pack
```

```text
kohaku.yaml:14: Class 'MyTol' not found in package my_pack.tools.my_tool; did you mean 'MyTool'?
creatures/researcher/config.yaml:6: Unknown built-in tool: 'raed'
my-pack: faults: 2
```

Each fault is one line, and the exit code is `1`. What works but may surprise, such as a
skill without a `description`, is a line with `note:` and changes no exit code. The code of
the package is imported, so check only what you would also install. In a CI:

```yaml
# .github/workflows/check.yml
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: pip install kohakuterrarium
      - run: kt validate
```

A library named in `python_dependencies` has to be installed there as well: `kt install .`
before the check does that.

A package written for 2.2: [From 2.2 to 3.0](from-2-to-3.md) says what to change, and how one
package serves both.

## Publishing

1. Push the repository to any git server and tag a version: `git tag v0.1.0`, then
   `git push --tags`. `version:` in `kohaku.yaml` says the same number.
2. Share the address: `kt install https://your/repo.git`. That is all a package needs.
3. To be found under **Library** → **Browse** and installed as `@your-package`, list it on
   [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket).

[Share a package](../tutorials/sharing-a-package.md) goes through all three.

### Versioning

Keep `version:` in sync with git tags. `kt update` re-resolves a marketplace package to its newest version whose author names your KohakuTerrarium (or, when none does, to the newest one, and says so) and swaps it in transactionally; a plain git clone is fast-forwarded. A package installed with an explicit version (`kt install @pkg@v1.2.0`) stays at it, and `kt update` says so; move it by installing again:

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## Extension discovery at runtime

When the framework loads a creature, the loader looks up tool/plugin names first in the creature's local config, then in installed packages' manifests. Package-declared tools are surfaced through `type: package` in config:

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: my_tool
    type: package          # resolved through the `tools:` list in kohaku.yaml
```

The same goes for I/O and triggers that a package declares:

<!-- kt-docs: needs kt-biome 4.2.0 -->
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
- **`kt update my-pack` says "skipped".** A linked folder is used where it lies, and a copied one has no address to ask. Install the folder or zip file again.
- **An update changed nothing in a running KT.** It waits until the creatures can restart without losing anything. The Library names what it waits for, with **Now** beside it ([more](#when-a-running-kt-uses-the-new-version)).
- **`kt update` refuses with "installed at pinned version".** You asked for that exact version at install time. Run `kt install @my-pack@<newversion>`, or `kt install @my-pack` for the newest.
- **"has no such repository, or it is private".** Check the address. For a private one, sign in to Git on the computer that runs KT, for example with `gh auth login`. In a terminal Git may ask for the login; for the page and the app it never waits for one.
- **`kt update` refuses with "local modifications".** The package is a git checkout of your own that is only linked. Commit or discard the changes there.
- **`python_dependencies` didn't install.** Confirm `kt install` had permission to install packages in the current environment (use a virtualenv or `pip install --user`). In a launcher-managed install the dependencies go to `runtime/package-deps/<abi>` under the config directory when the interpreter's site-packages is read-only or part of a macOS app; make sure that config directory is writable. A package that needs a different version of a library the release ships fails with a `PackageError` naming the conflict.
- **Package tool shadows a builtin.** An entry without `type: package` is the built-in tool. Add `type: package`, or rename your tool.

## See also

- [Creatures](creatures.md): packaging a creature.
- [Custom Modules](custom-modules.md): writing tools/plugins to ship.
- [Reference / CLI](../reference/cli.md): `kt install`, `kt list`, `kt extension`.
- [Reference / Python API](../reference/python.md#packages): the `kohakuterrarium.packages` facade.
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome): reference package.
