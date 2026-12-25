---
name: explore
description: 'Investigate a workspace question and return file evidence, read-only. Dispatch it whenever an answer means reading across many files; hand it the scope.'
category: subagent
tags: [search, exploration, analysis]
---

# explore

A lightweight, read-only investigation in a fresh context.

## Task shape

Supply the question, relevant paths or search boundaries, existing findings, and
what remains uncertain.

## Returns

**Answer**, **Evidence** with paths/symbols/line references, and **Limits** when
coverage is partial. A failed search reports its scope, not a claim of absence.

## Limits

- Inspection tools only: glob, grep, read, tree. No shell, writes, web, or delegation.

## Reference

A run is reminded to finish every 12 model calls and every 40 tool calls; nothing
stops it.
