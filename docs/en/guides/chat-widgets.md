---
title: Chat widgets
summary: Inline UI in replies, instant apps, what the canvas shows, and widget renderers for packages.
tags:
  - guides
  - frontend
  - plugins
---

# Chat widgets

A **widget** is interactive UI an agent puts into the conversation: an app in
the canvas, a card in the chat, a form in the side panel. Widgets are drawn by
**renderers** in the web interface, and partly in the terminal, and talk back
to the agent with messages.

Two optional builtin plugins let the agent answer with more than text:

| Plugin | How the agent uses it | Renderer | What the agent writes |
|---|---|---|---|
| `ui.declarative` | inline, in every reply | `kt.ui` | `<ui>` component tags mixed with Markdown |
| `ui.apps` | the `canvas` tool | `kt.app` | pages (HTML run in a sandboxed frame), documents, code and images |

Inline components are the everyday form: tables, charts, diagrams, stats and
small calculators written straight into the reply. A page made with `canvas`
is the full-page option for when inline UI is not enough: large interactions,
simulations, games and complex showcases.

This guide covers:

1. [Presenting your answer](#presenting-your-answer)
2. [Inline UI](#inline-ui)
3. [The canvas (`canvas`)](#the-canvas-canvas)
4. [What the canvas shows](#what-the-canvas-shows)
5. [For package authors](#for-package-authors)

## Presenting your answer

With either plugin on and a client that can draw it, the system prompt gets a
`## Presenting your answer` section right after the creature's own prompt. It
opens with "This chat shows more than text. Before you answer, choose the
form that serves the user best.", then one part per plugin, then "Plain
Markdown is for short answers and prose."

- `ui.declarative` adds the inline-components part while a client reports
  `kt.ui`: when to use each component, the markup, the props of the common
  components and one example. `info("ui:<name>")` gives the rest.
- `ui.apps` adds the full-page part while `canvas` is visible (a client
  reports `kt.app`).

The section follows the attached clients: it changes when a browser connects
or leaves, and is absent when no part applies. Plugins add parts through
`BasePlugin.presentation_contribution` (see [Plugins](plugins.md)).

## Inline UI

### Turn it on

```yaml
plugins:
  - name: ui.declarative
```

The web interface and ktui report `kt.ui` and draw blocks you can use. The Rich
CLI and the TUI report it too and print blocks as text (see
[In the terminal](#in-the-terminal)).
Headless runs and package outputs such as chat bots do not; there the section
is not in the prompt and the model writes plain Markdown.

### The markup

The model writes `<ui>` blocks between Markdown paragraphs:

```
Here is the split:

<ui title="Bill splitter">
  <state total={120} people={3} tip={10}/>
  <let each={round(total * (1 + tip / 100) / people, 2)}/>
  <grid columns={2}>
    <number label="Total" bind="total"/>
    <slider label="Tip %" bind="tip" min={0} max={30}/>
  </grid>
  <stat label="Each pays">{fmt(each, 2)}</stat>
  <button send="Split it so each pays {fmt(each, 2)}">Use this split</button>
</ui>
```

- A block starts with `<ui` at the start of a line, outside fenced code, and
  ends at the matching `</ui>`.
- `<state>` declares values inputs change (`bind`); `<let>` declares computed
  values, re-evaluated when state changes.
- `name="text"` may contain `{expr}`; `name={expr}` is a constant (number,
  list, `{key: value}` object) or an expression over state; a bare `name` is
  true. `{{` is a literal brace.
- Text between tags is content: Markdown for `text`, the value of `stat`,
  `badge` and `heading`, a button's label, and raw text for `code` and
  `diagram`.
- `send="…"` on a button or form sends that text as the user's next message.
  Everything else (sliders, tabs, toggles) runs in the browser without
  waking the agent.

The markup converts to the `kt.ui` v1 spec, so the same validator,
expression language and components serve both. Python and the frontend run
one conformance file, `tests/fixtures/kt_ui_markup.json`.

### Components

| Group | Types |
|---|---|
| Layout | `stack`, `grid`, `card`, `section`, `tabs` / `tab`, `accordion`, `divider` |
| Content | `text` (Markdown), `heading`, `badge`, `callout`, `quote`, `stat`, `progress`, `kv`, `list`, `steps`, `timeline`, `tree`, `table`, `code` |
| Pictures and links | `image`, `gallery`, `compare`, `icon`, `link`, `copy` |
| Data | `chart` (`bar`, `stacked`, `line`, `area`, `pie`, `scatter`, `radar`, `heatmap`, `gauge`), `diagram` (Mermaid source), `math` (LaTeX), `html` (a small sandboxed page) |
| Learning and time | `quiz`, `timer` |
| Input | `number`, `slider`, `text_input`, `select`, `radio`, `toggle`, `checkbox`, `date`, `rating` |
| Action | `button` (`set` changes state, `send` posts a message), `form` (`send` with the values its inputs bind) |
| Repeat | `each` (`items` expression, `as` name; adds `index`) |

Each `accordion` is one collapsible panel with a required `title` and child
components. `date="2026-12-01"` adds a date after the title, in the reader's
own language and form. Write several panels as siblings:

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

An `items` attribute is not supported on `accordion`; entries such as
`{title, content}` do not replace its title and children.

### Files from the working directory

`image`, `gallery`, `table` and `chart` take a file by its path:

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` is relative to the creature's working directory, or absolute inside
  it. An artifact URL of the same session also works.
- `table` and `chart` read CSV, TSV, JSON (a list of objects or lists, a
  `{columns, rows}` object, or an object of lists) and JSON Lines. `columns`
  picks and formats table columns by name; `x` and `y` name a chart's label
  column and value columns. Without them a table shows every column, and a
  chart uses the first column as labels and every other numeric column as a
  series.
- A table draws the first 500 rows that match its filter; a chart draws the
  first 1000 rows. Text files are read up to 2 MB, images up to 32 MB.
- The web UI reads the file when the block is drawn, so a reload or a resumed
  session shows the file as it is now. A missing or refused file shows a
  message in its place.
- The file's content stays in the browser component. It does not enter
  `state` or expressions, so no `send` can carry it.
- Remote URLs, `file:` URLs, network shares, files outside the working
  directory (through `..` or a symlink too) and files of other sessions are
  refused. A block cannot load a remote tracking pixel.
- Files are read on the machine that runs the creature.
- Terminals draw images and print the file name of a `table` or `chart`.

### Expressions

Numbers, strings, `true` / `false` / `null`, lists, `{key: value}` objects;
names from state, `let` and `each`; `.key` and `[i]`; `+ - * / % **`,
comparisons, `and` / `or` / `not`, `a ? b : c`. Functions: `round floor ceil
abs min max sum avg len pow sqrt clamp fmt pct range join keys values str
num`. Limits: 2 KB per expression, 10 000 evaluation steps, ranges of at most
1000 items. Both sides pass `tests/fixtures/kt_ui_expressions.json`.

### When a block is wrong

A block that does not convert or validate shows as an error box with its
source; the rest of the reply is unaffected. On its next request the model
gets one short note naming each failed block and its errors, for example
`root.children[0].value: is required`. The note includes the props and,
where available, a short example for up to three affected components.
Validation paths identify the affected component even when it is nested or
the error only names a missing property. Invalid attributes remain invalid;
the model receives guidance for its next reply, not an automatic rewrite.

### In the terminal

[ktui](ktui.md) draws blocks with controls: `tab` goes into the newest one, and
the last line of the screen names the keys. `←` `→` change a value, `enter`
presses a button, `esc` leaves the block. In the inline layout a block keeps
its last values and takes no more input once the conversation goes on.

The Rich CLI (`kt run --mode cli`) and the TUI print each closed block as its
text form: stats, tables, lists, a chart as its series, buttons as `[label]`.

While a block streams, terminals show "building UI" instead of the raw tags.
Terminals draw no pages, so `ui.apps` does not offer `canvas` there; list
`canvas` under `tools:` to have it in every client.

## The canvas (`canvas`)

Enable the plugin on a creature:

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: common   # default; [] = no network
      default_surface: canvas # or chat
      max_document_kb: 256
```

The tool, its technical guidance and its part of
[Presenting your answer](#presenting-your-answer) exist for the model only
while a client that renders `kt.app` is attached (the web UI announces its
renderers when it connects). With `canvas` listed under `tools:` it is offered
in every client, and the options of the plugin still apply. What a creature
makes while nobody looks, a page too, waits in the session.

### What a page can do

A page is one HTML document. Inside it, `window.kt` gives:

| Call | Meaning |
|---|---|
| `kt.data` | JSON the tool passed as `data` |
| `kt.state.get()` / `kt.state.set(patch)` | state kept with the app across reloads and resume |
| `kt.send(name, data)` | a message to the agent; needs a recent user click in the app |
| `kt.openLink(url)` | opens a link after the user confirms |
| `kt.on("theme" \| "data" \| "state", fn)` | changes pushed by the host |

Style apps with the dashboard tokens: `--kt-bg`, `--kt-fg`, `--kt-muted`,
`--kt-card`, `--kt-border`, `--kt-accent`, `--kt-font`, `--kt-mono`.

A message the tool is not waiting for reaches the agent as an ordinary
`widget_event` trigger, marked as untrusted content. With `wait_for`, the
tool call returns the first matching message instead, or a script error the
app hit while the call was waiting.

A page that fails shows its script errors in one line above it; a click opens the
list. The creature that made the page reads them, with their line in its source,
together with the next message: each once, at most five of a version, only of the
newest version, and marked as untrusted. Nobody is woken for them.

### Sandbox and network

- The frame is `sandbox="allow-scripts allow-forms"`: an opaque origin, so
  no cookies, no dashboard storage, no access to the parent page and no
  credentialed calls to the API.
- A Content-Security-Policy is placed before the app's own markup.
  `connect-src` is always `'none'`: an app cannot fetch, open WebSockets or
  send beacons. A policy the app declares itself can only narrow this one.
- `allowed_hosts` opens script, style, font and image loading from the
  listed hosts. Presets: `common` (jsDelivr, cdnjs, unpkg, esm.sh, Google
  Fonts, Tailwind Play CDN), `fonts`, `tailwind`. A list may mix presets and
  bare host names: `[common, cdn.example.org]`. These hosts serve almost any
  public package, so the list widens which code can run, never where data
  can go.

### Changing a pearl

`canvas(action="edit", pearl=<id>, edits=[{find, replace}])` changes the text,
each `find` matching exactly once; `content` or `path` replaces it as a whole.
Each change is a version. `version` names the one the change starts from;
without it the last one the creature saw counts. When a newer one exists, by the
creature or the user, `edits` that fall on places it left alone are applied to
it, and the call says what had changed meanwhile. Any other change changes
nothing: the call returns the newer version, so the creature repeats its change
on it and nobody's words are lost.

`canvas(action="read", pearl=<id>, version=<n>)` returns one version, by
default the newest; without `pearl` it lists all pearls of the session. Other
creatures of the session can read a pearl, its maker changes it. After context
compaction the content in old calls is shortened; `read` returns it.

### Former names

`show_app` and `canvas_image` are former names of `canvas`. Configs, permission
lists, saved sessions and calls with their arguments (`html`, `update`,
`patch`, `read`, `path`) keep working. A config that lists any of the three has
the one tool, in every client.

## What the canvas shows

The canvas holds **pearls** and the chat widgets the user opens there with "Open
in canvas". A pearl is something a creature made, kept in the session with every
version:

| Kind | Made by |
|---|---|
| `page` | `canvas`: HTML that runs in a sandboxed frame |
| `doc` | `canvas`: Markdown |
| `code` | `canvas`: code or other plain text |
| `image` | `canvas` with the `path` of a file, or image generation; an image generated from one that a pearl holds is that pearl's next version |

Each version has a card in the chat, except pictures that the message shows
itself. The canvas header lists the versions; an earlier one can be
compared with the latest, or restored, which adds it as a new version. The
canvas opens by itself only for the first pearl and only when the side is free,
and what was open is open again after a reload.

A page, document or code is on the canvas while the creature still writes it: a
document as it reads, a page and code as source; the page is drawn once it is
complete. **Watch** beside "Writing for the canvas…" opens it, on a phone too. A
call that is stopped leaves no version.

A document is drawn as the chat draws Markdown, or shown as source; code has
line numbers and the colours of the language its title names (`rate.py`).

The user changes the title and text of a page, document or code with the pencil
in the header, while the session runs. Saving makes a version of theirs. When the
creature made a newer one meanwhile, nothing is overwritten: the user compares
the two and chooses. With the user's next message the creature reads one line
that says which pearl changed and how much, with the changed lines when they are
short; a change alone never wakes it. On a phone the text cannot be changed.

With the hand in the header the user points at a place: a click takes an element
of a page or a paragraph, heading or cell of a document, a drag takes an area of a
page or image, or lines of the source. On a phone it is a tap, and a finger draws
an area on pictures and `<canvas>` drawings. The place stands above the draft to
the creature that made the pearl, and goes out only when the user sends the
message. The creature reads which pearl and version it is, where the element is in
the page, its text, the lines or the area in percent. What comes from the pearl is
marked as untrusted. The sent message shows the place too; a click on it opens that
version.

The **Pearls** page of the Library lists what the creatures of every session made,
running or not, with a search over title, creature, session and project. Opening
one opens its session, resumed if necessary, with the pearl on the canvas. With
accounts it lists the sessions that the account's own session list shows.

Code blocks stay in the chat until the user chooses "Open in canvas": the block
is then a pearl of that creature, an HTML block a page and a Markdown block a
document. The changes of `write`, `edit` and `multi_edit` show in the tool
block. `##canvas##` / `##artifact##` markers in assistant
text are shown too; they are deprecated.

## For package authors

- **Backend.** A tool or plugin opens a widget through
  `context.widgets.open(renderer, spec, title=..., surface=..., fallback=...)`
  and gets a `WidgetHandle` (`update`, `close`, `wait`, `messages`, `state`).
  `open` raises `RendererUnavailable` when no attached client renders the id.
- **A side note.** A `kt.ui` spec with `"layout": "line"` is one small, muted
  line beside the conversation instead of a framed block; with an `accordion`
  as its root it opens on a click. Close it right after opening when nothing
  in it is to be answered. ktui shows it in the same way, also after a resume;
  its inline mode shows the title only.
- **One question.** `await context.widgets.ask(renderer, spec, names={...},
  timeout_s=..., **open_options)` opens a widget, returns its first message
  with a name in `names` (or `None` on timeout or close), and closes the
  widget on every exit, cancellation included. An answer sent the moment the
  widget arrives is kept. Prefer it to `open` + `wait` + `close`.
- **Visibility.** A tool that needs a renderer declares
  `requires_renderers = frozenset({"pkg.board"})`; it is hidden from the
  model, prompt included, while no attached client renders it.
- **Frontend.** Register a renderer with a `kind: widget` contribution and
  `kt.registerWidgetRenderer(id, component, {version, surfaces})` (see
  [UI extensions](ui-extensions.md)). The component gets `widget` (`id`,
  `spec`, `state`, `surface`, …) and `host` (`send`, `setState`,
  `openInCanvas`, `theme`).
- **Renderer hooks.** A renderer registered in the app itself
  (`registerWidgetRenderer` from `src/ext/kinds/widgets.js`, also exported by the
  shared chat package) takes more optional functions. The first three
  below are called with `{widget, store, tab}`. `store` is the chat store whose connection
  carried the widget; its `submitWidgetMessage(tab, widget.id, name,
  data)` replies to the creature, and `ownsInput(ids)` says whether that
  store sent one of the given input ids.
  - `onOpen` runs once per widget, when its open frame arrives on the live
    connection, whether or not the chat already shows a row for it.
  - `onClose` runs once for a widget that opened live: on its close frame
    (`ctx.reason` is the server's reason), or with `ctx.reason =
    "disconnected"` when the store gives its connection up (the socket
    closes with no reconnect, or the store is unbound or rebound). A
    transient reconnect keeps the widget open.
  - `onAck` runs for every live `widget_ack` of such a widget, also
    shortly after it closed; `ctx.status` is `accepted`, `dropped`,
    `unknown` or `rate_limited` and `ctx.kind` is `message` or `state`.
  - `hidden(widget)` returning `true` makes the chat draw nothing for the
    widget, frame included; `bare(widget)` returning `true` makes it draw
    only the component, without the buttons and the "closed" note.

  The first three do not run for widgets rebuilt from history. Package `kind: widget`
  contributions do not take these options.
- **Compaction.** A tool can shorten its own old calls by overriding
  `BaseTool.compact_arguments(args)`; the default keeps arguments unchanged.
