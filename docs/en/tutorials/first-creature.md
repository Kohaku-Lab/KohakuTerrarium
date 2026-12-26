---
title: Your first creature
summary: Take a ready creature, run it, and make it your own with another prompt and more tools.
tags:
  - tutorials
  - creature
  - getting-started
---

# First Creature

**Problem:** you have KohakuTerrarium installed and you want a creature
of your own. The quickest way is to take a ready one and change it; this
page does that.

**End state:** you have run an out-of-the-box creature, resumed a
session, forked the creature into your own folder, changed its system
prompt, added two tools, and run it again.

**Prerequisites:** `kt` on your `PATH` (`uv pip install -e .` from the
repo, or a released install) and an API-capable machine. With `pip`, `kt ui` needs the
extra `ktui`: `pip install "kohakuterrarium[ktui]"`.

A creature is a standalone agent: controller + input + output + tools
(+ optional triggers, sub-agents, plugins). This tutorial walks the
shortest path that touches all the relevant moving parts.

## Step 1: Install the default package

Goal: get the shipped creatures (general, swe, researcher) onto
your machine so you can reference them with `@kt-biome/...`.

```bash
kt install https://github.com/Kohaku-Lab/kt-biome.git
```

`kt install` takes a git URL or a local path. After this finishes, the
package lives at `~/.kohakuterrarium/packages/kt-biome/` and any
config can reference it via `@kt-biome/...`.

Verify:

```bash
kt list
```

You should see `kt-biome` and the creatures it contains (`general`,
`swe`, `researcher`).

## Step 2: Authenticate to an LLM

Goal: pick one provider and log in. The SWE creature uses the default
model; you need a credential for it.

If you have a ChatGPT subscription and want OAuth:

```bash
kt login codex
```

Otherwise, set a key for any other backend (OpenAI, Anthropic,
OpenRouter, …) via:

```bash
kt config key set openai
```

You can also set a default model preset so you do not need `--llm` on
every command:

```bash
kt model list
kt model default codex/gpt-6.2-sol
```

## Step 3: Run an out-of-the-box creature

Goal: see a complete creature work before you change anything.

```bash
kt ui @kt-biome/creatures/swe
```

Ask it something simple:

```text
> list the python files in this directory
```

It should stream the answer, call tools (`glob`, `read`), and show the
output. Exit with `/exit`, or Ctrl+C twice while idle. On exit,
`kt` prints a resume hint that looks like `kt resume <session-name>`;
sessions auto-save to `~/.kohakuterrarium/sessions/*.kohakutr`.

## Step 4: Resume the session

Goal: confirm that sessions are persistent and resumable.

```bash
kt resume --last
```

This picks up the most recent session. You are back in the same
conversation with the same memory, tool history, and model. Exit
again when you are done.

## Step 5: Fork the creature into a local folder

Goal: have a creature you own, layered on top of the SWE one.

```bash
mkdir -p creatures/my-swe/prompts
```

`creatures/my-swe/config.yaml`:

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md
```

`creatures/my-swe/prompts/system.md`:

```markdown
# My SWE

You are a careful repo-surgery agent.

House rules:
- read before editing, always
- keep diffs small and obvious
- when unsure, ask rather than guess
```

`base_config` pulls in everything from the SWE creature: LLM defaults,
tool set, sub-agents, the upstream system prompt. Your `system.md` is
appended to the inherited prompt (prompts concatenate along the
inheritance chain). Everything else you did not set stays inherited.

That includes provider-native tools too. If the inherited creature runs on a
backend that advertises native capabilities, those can appear automatically
without being listed under `tools:`.

## Step 6: Add tools

Goal: extend the inherited tool list. The SWE creature has no tools for
Jupyter notebooks; add the two.

Edit `creatures/my-swe/config.yaml`:

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md

tools:
  - { name: notebook_read, type: builtin }
  - { name: notebook_edit, type: builtin }
```

Lists like `tools:` and `subagents:` **extend** the inherited list
(deduplicated by `name`) unless you opt out via `no_inherit:`. So this
adds both to the SWE tool set without re-declaring the other entries.

## Step 7: Run your creature

```bash
kt ui creatures/my-swe
```

Ask it for something that needs the new tools:

```text
> create demo.ipynb with one cell that prints the squares of 1 to 5
```

You should see the house rules from your system prompt take effect,
and a call of the new `notebook_edit` tool. KT asks before a creature
changes something: press `F2`, choose **Allow once** with the arrow
keys, and press Enter.
[Asking before changes](../guides/asking-before-changes.md) says what
is asked and how to switch it off. Exit cleanly; the session saves
automatically.

## What you learned

- A creature is a **folder with a config**, not a prompt.
- `kt install` + `kt login` + `kt ui` is the whole OOTB flow. `kt run` starts
  the same creature for scripts: `kt run creatures/my-swe --task "..."` does one
  task and ends.
- `kt resume` brings back a full session from disk.
- `base_config: "@pkg/creatures/<name>"` inherits everything; scalars
  override, `tools:` / `subagents:` extend.
- `system_prompt_file` concatenates along the inheritance chain.
- Some tools can be auto-injected by the active provider, so the visible
  tool inventory is not always only the YAML list.

## What to read next

- [Where a behaviour belongs](thinking-in-modules.md): a creature in a
  group that reads every message without answering each one.
- [A creature from scratch](creature-from-scratch.md): what each part does,
  beginning with an empty file.
- [Creatures](../guides/creatures.md): every config field, in context.
- [Configuration reference](../guides/configuration.md): the exact
  schema and inheritance rules.
- [First custom tool](first-custom-tool.md): when `builtin` is not
  enough.
- [What is an agent](../concepts/foundations/what-is-an-agent.md): the
  mental model that makes the config shape make sense.
