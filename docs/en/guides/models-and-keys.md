---
title: Models and keys
summary: Connect a model provider, store its key or sign in, choose the default model, and change the model of one session.
tags:
  - guides
  - models
  - keys
---

# Models and keys

A creature needs a model, and most models need a key or a sign-in. This page is for connecting
a provider, choosing the model that new creatures use, and changing the model of a creature that
is already there.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Connect a first model | Settings → **Setup and tutorial** | `/setup` | `kt setup` |
| Enter a key | Settings → **Providers** | `ctrl+k` → **API keys** | `kt config key set <provider>` |
| Sign in with a subscription | Settings → **Providers** | `/login <provider>` | `kt login codex` |
| Add a provider or your own model server | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config provider add` |
| Delete a provider; each place asks whether its presets go too | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config provider delete <name>` |
| Save a model as a preset | Settings → **Models** | `ctrl+k` → **Your models** | `kt config llm add` |
| Choose the default model | Settings → **Models** → the preset → **Set as default** | `ctrl+k` → **Default model** | `kt model default <name>` |
| Change the model of a running creature | The model's name in the chat | `/model` | |
| Start with another model once | | | `--llm <name>` with `kt-ui`, `kt run` or `kt resume` |
| Check that it works | | | `kt doctor`, or `kt doctor --ping` for one real request |

With [accounts](authentication.md) on, only an administrator sees Providers and Models. On a KT with
[several machines](laboratory.md), **Manage on** in Providers chooses whose keys you change.

## Which model a creature uses

The first of these that is set:

1. the model given with `--llm`, or chosen in the session;
2. `controller.llm` (or `controller.model`) in the creature's [configuration](configuration.md#how-do-i-switch-the-model);
3. the default model.

A choice in a session changes that one creature. The others in the session, and new sessions, keep theirs.

A model is written `provider/name`, for example `codex/gpt-6-sol`. `kt model list` shows those you
have a key for, `kt model list --all` every one; variations such as the reasoning effort follow an `@`: `anthropic/claude-opus-4.7@reasoning=xhigh`.

## Where keys are kept

| What | Where |
|---|---|
| Keys | `~/.kohakuterrarium/api_keys.yaml`, or the [system keychain](desktop-app.md#api-keys-in-the-system-keychain) |
| Codex sign-in | `~/.kohakuterrarium/codex-auth.json` |
| Presets, providers, default model | `~/.kohakuterrarium/llm_profiles.yaml` |

A key you stored counts before one in the environment, such as `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.
`kt config key list` shows which providers have one.

## When the model does not answer

- **No model set.** Choose a default model, or start with `--llm`.
- **The provider refuses the key.** Enter it again and send the message again: an open session uses
  the new key and keeps its conversation.
- **Not sure what is wrong.** `kt doctor` checks the credentials, `kt doctor --ping` makes one real
  request, which the provider charges.

## See also

- [Configuration](configuration.md): browse a provider's models, presets, GPT-6 through Codex.
- [Cost](cost.md): what a session spends, and how to spend less.
- [Configuration reference](../reference/configuration.md): every field of providers and presets.
