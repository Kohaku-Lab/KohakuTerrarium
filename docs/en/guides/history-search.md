---
title: History search
summary: "Find what was said in any session, by words or by meaning: in the page, on the command line, and by the creature itself."
tags:
  - guides
  - history
  - embedding
---

# History search

"What was the name of that file from last week?" Everything a session said and did can be searched.

- **All sessions**: the search on the page **History**, or `Ctrl+K`. It covers titles, summaries and what you and the creatures said.
- **One session**: **History** → **View** → [**Find**](inspector.md#find). It also covers what tools returned, and can search by meaning.
- **By the creature**: ask it. Its tool `search_history` finds what was said before a compaction, by itself or a teammate.

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="A search in History for 3 a.m.: the session found by what was said, with View and Resume" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="A search in History for 3 a.m.: the session found by what was said, with View and Resume" width="536">

By words works at once. By meaning needs a small model for the index, which comes with KT.

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Search a saved session | **History** → **View** → **Find** | | `kt history search <session> <query>` |
| Build the index for search by meaning | **History** → **View** → **Find** → **Build embeddings** | | `kt history index <session>` |
| Choose the embedder of a creature | **Studio** → the creature → **More settings** → **Finding what was said before** | | `history.embedding` in its config |
| Let the creature search | Ask it; its tool is `search_history` | The same | |

## Search from the CLI

```bash
kt history search "fix the login" "auth bug"                # auto mode (hybrid if vectors exist, else fts)
kt history search "fix the login" "auth bug" --mode fts     # keyword only
kt history search "fix the login" "auth bug" --mode semantic
kt history search "fix the login" "auth bug" --mode hybrid
kt history search "fix the login" "auth bug" --agent swe -k 5
kt history search "fix the login" "auth bug" --type tool_result --tool bash
```

Modes:

- **`fts`**: BM25 over FTS5. No embeddings needed. Fastest. Blocks with every word come first, then blocks with some of them; quotes keep words together. A part of a Chinese, Japanese or Korean sentence matches too.
- **`semantic`**: pure vector similarity. Needs an index. Great for paraphrases.
- **`hybrid`**: Reciprocal-rank fusion of keyword and semantic rankings.
- **`auto`**: picks the richest mode the session supports.

`-k` caps results (default 10). `--agent` filters to one creature inside a terrarium session, `--type` (repeatable) to a type of event, `--tool` to the calls and results of one tool.

## Search from an agent

The built-in `search_history` tool exposes the same engine to the controller:

```yaml
# creatures/my-agent/config.yaml
tools:
  - read
  - write
  - search_history
history:
  embedding:
    provider: model2vec
    model: "@base"
```

When the LLM calls `search_history`, the tool runs over the *current* session's index. Agents can look up what they (or their teammates) said in earlier rounds without explicit RAG scaffolding.

`search_memory` is the former name of the tool. Configs, permission lists and
recorded sessions that use it keep working; models are shown the new name only.

Live searches keep model loading and encoding off the session's storage thread,
so a stalled embedder does not prevent history reads, event persistence, or graph
shutdown. `fts` never loads or calls an embedder. `auto` and `hybrid` answer with
keywords if a model operation fails or takes too long; the tool result says so.
Explicit `semantic` tool calls return an error instead. The Studio live-search
adapter falls back from semantic to FTS and includes a `warning` field, which the page
shows above the results: that the search goes by words only, and why.

A search waits up to 30 seconds for indexing, then answers from what is indexed
and says how much that is. Indexing goes on in the background, also when the
search was cancelled, and continues where it stopped after a restart. A model
call that is still running is never repeated: later searches use keywords until
it ends. Keyword and vector indexing keep separate progress.

Tool args (shape; concrete syntax depends on your `tool_format`; bracket shown):

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

Every hit is shown between its neighbours (`before` and `after`, 1 each by
default, 10 at most); `k` is 5 by default, 50 at most. A tool call or result is one
line: tool, main argument, status, size and the matching text; `full` shows it all. `types`, `tool` and `rounds` (`7`, `5-9`,
`5-`, `-9`) narrow the search and apply before ranking.

### Navigate a search result

Pass a returned opaque anchor to `search_history(anchor=..., before=3, after=3)`.
Follow neighboring anchors to walk through events, or use the returned
`next_offset` with the same anchor and scope to read a long event.

- `scope="selected"` (default) follows the anchor's pinned branch view.
  Unknown neighbors are skipped; a focus of unknown lineage requires raw scope.
- `scope="raw"` reads physical neighbors of the same agent, including other
  branches, with recorded turn/branch coordinates. Query-mode search remains
  selected-lineage only.

Earlier searches and their results are never hits. A notice says when a search
covers only a part of the history.

For RAG over *external* sources, build a custom tool or a [plugin](plugins.md) that calls your vector store.

## Embedding providers

Three providers, pick one that matches your environment:

| Provider | What it needs | Notes |
|---|---|---|
| `model2vec` | no torch, pure NumPy | Extremely fast, smallest install. Quality is good for keyword-adjacent retrieval, weaker for long-form semantic. |
| `sentence-transformer` | `torch` | Slower but much stronger semantic quality. GPU-friendly. |
| `api` | network + API key | A remote embedder with an OpenAI-compatible address. Best quality, pay per call. |
| `auto` (default) | (none) | `model2vec`, which is installed with KT; without it `sentence-transformer`, and without both, keywords only. Never a paid service. |

Preset model names. Each belongs to one provider; a name the provider does not have is
an error:

- `model2vec`: `@tiny` (about 2 MB), `@base` (8 MB), `@retrieval` (made for search), `@best`,
  `@multilingual` (101 languages), `@multilingual-best` (51 languages; used when nothing is
  chosen), `@science` (papers).
- `sentence-transformer`: `@tiny`, `@small`, `@base` (used when nothing is chosen), `@nomic`,
  `@gemma` and `@multilingual` (70 languages and more).
- `api`: the name the service gives its model; `text-embedding-3-small` when nothing is chosen.

You can also pass a Hugging Face path directly.

## Build an index

```bash
kt history index "fix the login"
```

With explicit options:

```bash
kt history index "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

`--dimensions` is Matryoshka truncation; use it to shrink vectors on the fly when the model supports it.

Incremental: running `kt history index` again only indexes new events.

Neither this nor a search writes to the session file, also while the session runs: the
index is a file of its own in `.kt-search` beside the sessions. A session of an older
format is not converted for it, and keeps its index when it goes on in a new file.
Vectors that an older version wrote into the session file are used again.

## Configuring the search in a creature

```yaml
history:
  embedding:
    provider: model2vec       # or sentence-transformer, api, auto
    model: "@retrieval"       # preset or HF path
```

`embedding` under `memory:` is the former place of these settings and is read the
same way.

Live searches refresh the current agent's index as needed; FTS does not require an embedding provider.

## What's searchable

The index holds selected-lineage user input, trigger content, assistant text,
tool calls and nonempty tool results as searchable blocks. It follows the
same persisted branch view as Resume (or the default history selection).
Content eligibility does not depend on whether the Agent is processing:
late background results and synchronous follow-up calls are indexed too.
Distinct error and output payloads share the existing index text budget.
Round/block labels remain compatibility grouping metadata; source Anchors
identify exact physical events.

Search returns `SearchResult` records with:

- `content`: the matched text
- `agent`: which creature produced it
- `block_type`: `user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`, `block_num`: compatibility grouping labels, not exact event locators
- `score`: match quality
- `ts`: timestamp

## Rebuild a Session's search index

Close **all** readers and writers of the Session, including external processes.
Rebuild the whole Session, not individual agents:

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

Existing vector rows require an explicit choice (or the interactive prompt):
recompute embeddings, which may download a model or incur API charges, or
drop the old vectors and disable semantic retrieval until re-embedded.
If no vectors exist, the default rebuild is FTS-only and preserves embedding
preferences.

Rebuild restores physical source references and content skipped by old
projection rules. It uses the selected branch view, so an old all-branch
index may become narrower. It does not modify original events, ancestry or
external artifacts. Missing source namespaces, unreadable events and
unsupported archive formats are refused before index replacement.

A verified logical SQLite backup includes prior indexes and committed WAL
data; the index beside the session is copied to a `.search` file next to it. Rebuild
updates the existing database in place. A session of an older format is converted first:
its file stays as it is and is the backup, and the command names the new file. If maintenance fails
after updates start, the indexes and embedding configuration may be
inconsistent. **Keep the Session offline until a rebuild succeeds or the
backup is restored.** Resume and ordinary search do not guarantee detection
or repair of a partially rebuilt index. This also applies to an interruption
that prevents the command from reporting an error. Keep the backup and do
not delete WAL/SHM files manually.

Ordinary searches need none of this. The first search builds the index beside the
session on its own. An index that an earlier version wrote into the session file stays
there and takes room; a rebuild gives it back.
A branch change needs no work on the index.

## Inspecting programmatically

```python
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.source_events import sourced_events

store = SessionStore("~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr")
index = HistoryIndex(store.path, store=store)

index.index_events("swe", sourced_events(store, "swe"))
results = index.search("refactor", mode="fts", k=5)
for r in results:
    print(r.agent, r.source_ref, r.content[:120])

index.close()
store.close()
```

## Troubleshooting

- **`No vectors in index`.** You ran `--mode semantic` without first running `kt history index`. Either build the index or use `--mode fts`.
- **Slow `kt history index`.** `sentence-transformer` is CPU-bound by default. Install torch with CUDA, or drop to `model2vec`.
- **Provider install fails.** `kt history index --provider model2vec` has no native deps and works everywhere. `sentence-transformer` needs `torch`; `api` needs nothing more than an OpenAI-compatible address and a key (`base_url`, `api_key_env`).
- **Hybrid mode returns noise.** Lower `-k` and prefer `semantic` over `hybrid` for paraphrase-heavy queries; prefer `fts` for literal-phrase queries.
- **Missing hits.** Look for a notice that indexing is unfinished, and check the selected branch: other branches are not searched. The first 50,000 characters of a tool result are searched.

## See also

- [The creature's memory](../concepts/modules/history-and-compaction.md#the-creatures-memory): notes that a creature keeps itself; a search is not needed for them.
- [Sessions](sessions.md): the `.kohakutr` file that is searched.
- [Plugins](plugins.md): seamless-memory plugin pattern (`pre_llm_call` retrieval).
- [Reference / CLI](../reference/cli.md): `kt history index`, `kt history search`, and `kt history rebuild` flags.
- [Concepts / history and compaction](../concepts/modules/history-and-compaction.md): the design rationale.
