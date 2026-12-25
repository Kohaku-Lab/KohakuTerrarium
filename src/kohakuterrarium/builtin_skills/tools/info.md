---
name: info
description: 'Use it for tool and sub-agent docs or skill previews. Not for applying a skill - use skill directly.'
category: builtin
tags: [docs]
---

# info

Returns the complete reference for one named function, including material the
system prompt never carries.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| name | string | yes | Tool, sub-agent, or skill name, or a plugin topic `prefix:topic` |

## Behavior

- A name with a plugin's prefix (`ui:quiz`) loads that plugin's topic;
  `prefix:` alone lists its topics. Plugins name their prefix in their own
  prompt guidance.
- Reading a tool's docs here is what unlocks any tool that requires a manual
  read before first use.
