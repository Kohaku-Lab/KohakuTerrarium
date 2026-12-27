---
title: Implementation notes
summary: Deep dives into how specific subsystems actually work, for contributors and curious readers.
tags:
  - concepts
  - impl-notes
  - internals
---

# Impl notes

Several specific implementation choices that deserve their own short
concept doc, not because a user has to know them to use KT, but
because they surface design decisions that recur elsewhere and are
useful mental models in their own right.

- [Non-blocking compaction](non-blocking-compaction.md): how a
  creature summarises its own history without pausing the controller.
- [Stream parser](stream-parser.md): when the tools of an answer start,
  and how calls written as text are recognised.
- [Prompt aggregation](prompt-aggregation.md): how the final system
  prompt is assembled (base + tools + hints + topology + named
  outputs + plugins), and why `tool_doc_mode` lets you choose "ship full
  docs" vs "load on demand."
- [Session persistence](session-persistence.md): the dual-store model
  (append-only event log + the conversation at each step) that lets one
  `.kohakutr` serve resume, human search, and agent-side RAG.
- [Graph and sessions](graph-and-sessions.md): how the terrarium
  engine computes connected components, mutates topology under
  hot-plug calls, and keeps the session store consistent across
  auto-merge and auto-split.
- [Bounded shutdown](bounded-shutdown.md): how `Agent.stop` bounds
  caller waiting, keeps ordinary cancellation idempotent, and reports
  forced or abandoned work honestly.

Each doc follows the same shape: *problem → options considered → what
we do → invariants preserved → where it lives in the code.*
