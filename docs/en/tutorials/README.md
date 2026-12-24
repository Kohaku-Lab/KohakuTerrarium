---
title: Tutorials
summary: Step-by-step walk-throughs that take you from zero to a running agent.
tags:
  - tutorials
  - overview
---

# Tutorials

Tutorials are the guided path through KohakuTerrarium. Each one takes a
single capability and walks it end-to-end. Read one per sitting; run the
commands as you go.

Guides answer focused "how do I do X" questions. Reference pages are
lookup. Concept docs explain why things are shaped the way they are.
Tutorials are the bridge: a concrete build that makes one idea click.

## Order

Not sure where to begin? [Start here](start-here.md): use it, build your
own, or put it into your program.

Build a creature yourself and learn what each part does:

1. [A creature from scratch](creature-from-scratch.md): begin with a file
   that has only a name and instructions, and add one thing at a time.
2. [Where a behaviour belongs](thinking-in-modules.md): what the model may
   decide, and what has to happen every time.
3. [First trigger](first-trigger.md): wake a creature when there is a new
   file.

Or go through one capability at a time:

1. [First Creature](first-creature.md): install, log in, run, resume,
   customise, add a tool. The single-agent loop end-to-end.
2. [First Terrarium](first-terrarium.md): wire two creatures together
   with channels, watch the messages flow, meet the honest limits.
3. [First Python Embedding](first-python-embedding.md): drive a creature
   from a Python script. Agents are values, not just CLIs.
4. [First Custom Tool](first-custom-tool.md): write a `BaseTool`
   subclass, register it via config, have the LLM call it.
5. [First Plugin](first-plugin.md): add behaviour at the seams:
   one prompt injector, one tool guard.
6. [First Package](first-package.md): a tool, a plugin with a setting and
   a creature in one folder that `kt install` installs.
7. [First Package in Studio](first-package-in-studio.md): a creature with a
   tool of its own, made in the page and taken to another computer.
8. [Share a package](sharing-a-package.md): give it to others from a git
   address, publish the next version, list it in the marketplace.

## Once you're running on a server

[Locking down your host](locking-down-your-host.md): four ascending
levels of auth, each 30 seconds away.  Start at Level 0 (do nothing
on the desktop), climb to host token / admin password / multi-user
as your situation demands.  Skip the theory in
[Authentication](../guides/authentication.md); this tutorial is the
copy-paste path.

## Where to go after

- [Creatures](../guides/creatures.md): the full config surface.
- [Terrariums](../guides/terrariums.md): more advanced topologies.
- [Custom modules](../guides/custom-modules.md): beyond one tool.
- [Plugins](../guides/plugins.md): every hook, and when to use each.
- [Programmatic usage](../guides/programmatic-usage.md): the Python
  surface in full.
- [Concepts](../concepts/README.md): the mental model this all rests on.
