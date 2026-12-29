---
title: Chat widgets
summary: Inline UI in replies, instant apps, what the canvas shows, and widget renderers for packages.
tags:
  - guides
  - frontend
  - plugins
---

# Chat widgets

A **widget** is interactive UI a creature puts into the conversation: an app in
the canvas, a card in the chat, a form in the side panel. Widgets are drawn by
**renderers** in the web interface, and partly in the terminal, and talk back
to the creature with messages.

Two builtin plugins, on by default, let the creature answer with more than text:

| Plugin | How the creature uses it | Renderer | What the creature writes |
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

## Where to set it

| To do | Web page, desktop app | ktui | Files |
|---|---|---|---|
| Switch inline UI or the canvas off or on for a running creature | `/plugin disable ui.declarative` in its chat; `ui.apps` | the same | |
| Part of a creature | **Studio** → the creature → **Plugins** | | `plugins:` in its config |

## Presenting your answer

With either plugin on and a client that can draw it, the system prompt gets a
`## Presenting your answer` section right after the creature's own prompt. It
opens with "This chat shows more than text. Before you answer, choose the
form that serves the user best.", then one part per plugin, then
"A single fact is one line; reasons and a conversation are prose."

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

It is on by default. An entry of its own states it in the config:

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

- A block starts with `<ui` at the start of a line, outside fenced code. A
  `</ui>` at the start of a line ends it, whatever is still open inside.
- `<state>` declares values inputs change (`bind`); `<let>` declares computed
  values, re-evaluated when state changes.
- `name="text"` may contain `{expr}`; `name={expr}` is a constant (number,
  list, `{key: value}` object) or an expression over state; a bare `name` is
  true. Braces around something that is no expression stay as written.
- Text between tags is content: Markdown for `text`, the value of `stat`,
  `badge` and `heading`, a button's label, and raw text for `code` and
  `diagram`.
- `send="…"` on a button or form sends that text as the user's next message.
  Everything else (sliders, tabs, toggles) runs in the browser without
  waking the creature.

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

A `card` takes an `icon` (a name of the `icon` component) and a `tone`, which
colours its edge. `kv` lays its fields out in up to four `columns`. A form for an
answer is a card with inputs and a `button send`; `<link style="button">` is a link
that looks like a button.

Each `accordion` is one collapsible panel with a `title` and child components.
`date="2026-12-01"` adds a date after the title, in the reader's own language and
form. Several panels are siblings:

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

### Files of the creature

`image`, `gallery`, `table` and `chart` take a file by its path:

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` is relative to the creature's working directory, or absolute. An artifact URL of the same session also works.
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
- Remote URLs, `file:` URLs, network shares outside the working directory and
  artifacts of other sessions are refused, and an account that is kept to its own
  folders sees no file outside them. A block cannot load a remote tracking pixel.
- Files are read on the machine that runs the creature.
- Terminals draw images and print the file name of a `table` or `chart`.

### Expressions

Numbers, strings, `true` / `false` / `null`, lists, `{key: value}` objects;
names from state, `let` and `each`; `.key` and `[i]`; `+ - * / % **`,
comparisons, `and` / `or` / `not`, `a ? b : c`; `list.map(x => …)` or
`list.map((x, i) => …)` computes a list, such as the data of a chart. Functions: `round floor ceil
abs min max sum avg len pow sqrt clamp fmt pct range join keys values str
num`. Limits: 64 KB per expression, 100 000 evaluation steps, ranges of at most
1000 items. Both sides pass `tests/fixtures/kt_ui_expressions.json`.

### What a block may look like

A reply is drawn as it was meant, also when it is not written exactly as above:

- **The end.** A block without `</ui>` ends after its last component; what
  follows is Markdown again. When a component inside is still open, it ends at a
  blank line followed by Markdown, such as a heading. Components that were not
  closed close themselves.
- **Values.** `value="200"` is a number and `open="true"` is a switch where the
  property wants one. Lists and objects may stand in quotes, as JSON, as a
  JavaScript object or as `a, b`, and may hold comments and trailing commas.
- **Names.** Usual synonyms work (`title` for a `stat` label, `variant` for
  `tone`), and so do HTML tags: `<li>`, `<tr>`, `<option>`, `<p>` and `<h2>`
  become the component they stand for. `class`, `style` and `id` are ignored.
- **Markdown** may stand directly inside a component that takes children.

A mistake costs the part it is in. An unknown component shows its children or its
text, a component with an unreadable property is drawn without it, and one that
cannot be drawn leaves a small line with its name. Only a block with nothing to
draw in it is shown as its source, folded.

The creature hears only of what did not reach the user. Its next request then
carries a short note with the number of the block, the reason, and the properties
of up to three components, for example
`- block 2: <pie3>: there is no such component`. A repair is not mentioned.

While a reply streams, a block shows what has arrived so far. The parts already
drawn stay as they are when the rest comes.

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

The plugin is on by default. An entry of its own sets its options:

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
| `kt.send(name, data)` | a message to the creature; needs a recent user click in the app |
| `kt.openLink(url)` | opens a link in the browser |
| `kt.on("theme" \| "data" \| "state", fn)` | changes pushed by the host |

Style apps with the dashboard tokens: `--kt-bg`, `--kt-fg`, `--kt-muted`,
`--kt-card`, `--kt-border`, `--kt-accent` (a button with white words),
`--kt-accent-text` (words in the accent colour), `--kt-font`, `--kt-mono`. A state has
`--kt-done`, `--kt-waiting` and `--kt-failed` for a dot, a bar or a line, and the same
names with `-text` for words.

`<link rel="stylesheet" href="kohaku-gems">` gives a page the look of KT: buttons, fields,
cards, lists, tables and icons as `kg-` classes. The page needs no network for it, it follows
light and dark, a downloaded page brings it along (about 60 KB), and the page's own styles
win. The creature takes it when you named no look, and reads the pieces with `info` on
`canvas:gems`.
Check boxes, fields and scroll bars follow the ground the page paints: light on a
light one, also in the dark theme. A page that sets `color-scheme` decides itself.

How much belongs on a page and how it looks is told to the creature in the documentation of `canvas`
(`info` on `canvas`): one question for each page, table and chart, each fact in one place, no slogans.

A message the tool is not waiting for reaches the creature as an ordinary
`widget_event` trigger, marked as untrusted content. With `wait_for`, the
tool call returns the first matching message instead, or a script error the
app hit while the call was waiting.

A page that fails shows its script errors in one line above it; a click opens the
list. The creature that made the page reads them, with their line in its source,
together with the next message: each once, at most five of a version, only of the
newest version, and marked as untrusted. Nobody is woken for them.

### Sandbox and network

- The frame is `sandbox="allow-scripts allow-forms allow-downloads"`: an opaque origin, so
  no cookies, no dashboard storage, no access to the parent page and no
  credentialed calls to the API.
- `localStorage` in the page is a stand-in: up to 48 KB, kept with the page as
  `kt.state` is. `sessionStorage` lasts until the page loads again. Links to the
  web and `window.open` go through `kt.openLink`; `navigator.clipboard.writeText`
  works after a click. `alert`, `confirm` and `prompt` show nothing.
- `<img src="photos/lake.png">` shows a picture by its path from the creature's working folder,
  if the name of the file stands in the page or its `data`. The page gets the
  picture alone; it cannot read or list files.
- A Content-Security-Policy is placed before the app's own markup.
  `connect-src` holds only the hosts that the user allowed above the page: without one
  an app cannot fetch, open WebSockets or send beacons. A policy the app declares itself can only narrow this one.
- `allowed_hosts` opens script, style, font and image loading from the
  listed hosts. Presets: `common` (jsDelivr, cdnjs, unpkg, esm.sh, Google
  Fonts, Tailwind Play CDN), `fonts`, `tailwind`. A list may mix presets and
  bare host names: `[common, cdn.example.org]`. These hosts serve almost any
  public package, so the list widens which code can run, not where data
  is meant to go. The user can allow a further host above the page, for that page or for
  all; the page can then load from it, request data from it and send to it.
- Words that the page gives no colour, or one of the `--kt-*` names, become dark on a light
  ground of an element and light on a dark one when they could not be read there.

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
creatures of the session can read a pearl; its maker, the creature that spawned the
maker and a privileged creature change it, also once the maker has left. After context
compaction the content in old calls is shortened; `read` returns it.

### Former names

`show_app` and `canvas_image` are former names of `canvas`. Configs, permission
lists, saved sessions and calls with their arguments (`html`, `update`,
`patch`, `read`, `path`) keep working. A config that lists any of the three has
the one tool, in every client.

## What the canvas shows

The canvas holds **pearls**, which a creature made and the session keeps with every version, and the
chat widgets the user opens there with "Open in canvas". What the user can do with them is in
[Canvas](canvas.md).

| Kind | Made by |
|---|---|
| `page` | `canvas`: HTML that runs in a sandboxed frame |
| `doc` | `canvas`: Markdown |
| `code` | `canvas`: code or other plain text |
| `image` | `canvas` with the `path` of a file, or image generation; an image generated from one that a pearl holds is that pearl's next version |

Each version has a card in the chat, except pictures that the message shows itself. A code block becomes
a pearl of its creature when the user opens it in the canvas: an HTML block a page, a Markdown block a
document. The changes of `write`, `edit` and `multi_edit` show in the tool block.

A user's change of a pearl wakes nobody. With the user's next message the creature reads one line that says
which pearl changed and how much, with the changed lines when they are short.

The creature reads which pearl and version a place the user points at is in, where the element is in the page,
its text, and the lines or the area in percent. What comes from the pearl is marked as untrusted.

`##canvas##` / `##artifact##` markers in assistant text are shown too; they are deprecated.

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
  widget on every exit, cancellation included. Give `of_person=False` when the renderer
  answers by itself, so that nobody is told that something waits for them. An answer sent the moment the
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
  (`registerWidgetRenderer` from `src/ext/kinds/chat/widgets.js`, also exported by the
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
