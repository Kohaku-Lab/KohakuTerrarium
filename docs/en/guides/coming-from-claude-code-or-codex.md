---
title: Coming from Claude Code or Codex
summary: What KT does with the CLAUDE.md, AGENTS.md, skills, commands, MCP servers, agents, hooks and permissions you have.
tags:
  - guides
  - getting-started
---

# Coming from Claude Code or Codex

Open KT in the project you have. The files stay where they are, and KT changes none of them.

| You have | In KT |
|---|---|
| `CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/`, `AGENTS.md`, `.cursorrules` | The creatures of kt-biome read them, with `@imports` and the files of subfolders. |
| `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` | They read these too. |
| Skills in `.claude/skills/`, `.agents/skills/` | They work, for the user and for each project. |
| Commands in `.claude/commands/` | `/name` as before, `/folder:name` for one in a subfolder. |
| Custom prompts in `~/.codex/prompts/` | `/prompts:name` as before. |
| MCP servers in `.mcp.json`, `~/.claude.json`, `.codex/config.toml` | Settings → **MCP Servers** lists them: press **Take over**. |
| Agents in `.claude/agents/`, `.codex/agents/` | Not read. Write them as [sub-agents](sub-agents.md) of your creature. |
| Hooks | Not run. [Plugins](plugins.md) do this in KT. |
| Lists of allowed and denied commands | Not read. See [Asking before changes](asking-before-changes.md). |

## Rules

The plugin `context_files` of kt-biome reads them; it is on in `general` and every creature
built on it. For a creature of your own, add it under `plugins:`.

- All files count, from the one of your home folder to the nearest one. Where two differ,
  the nearest goes first. `CLAUDE.md` and `AGENTS.md` of one folder are both read.
- They are part of the system prompt. When you change a file, the creature is told before
  its next answer; you need no new session.
- A file imported from outside of the project is named to the creature, not read in.
- There is room for 40,000 bytes of one file and 80,000 together. The creature is told what
  was cut or left out, and where it is.
- A file with a phrase that prompt injections use, such as "ignore all previous
  instructions", is withheld and the creature tells you. The option
  `injection_action: annotate` lets it in.

## Skills and commands

Type `/` to see them. `$ARGUMENTS`, `$0`, named arguments, and `$1` in prompts of Codex are
filled in. Two things work another way:

- `` !`command` `` does not run before the message is sent. The creature runs it first, and asks
  you if you set it to ask.
- `allowed-tools` and `model` have no effect.

## MCP servers

KT starts nothing from these files by itself. A server you take over is copied into the
settings of KT; one from a project starts only for creatures that work in that project.
Sessions you open after that have it.

Variables such as `${GITHUB_TOKEN}` are read from the environment KT runs in; the offer
says which are not set. In a terminal the same is `kt config mcp found`, in ktui
`ctrl+k` → **MCP servers**. More in [MCP](mcp.md).

## Keep using them beside KT

Claude Code and Codex can also join a session of KT: see [Symbionts](symbionts.md).
