"""What ``info("canvas:gems")`` tells: the pieces of the Kohaku Gems style sheet."""

GEMS_TOPIC = "gems"
GEMS_DOC = """# canvas:gems

Kohaku Gems, the look of KT, for a page. Take it when the user named no look of
their own; what they ask for always wins, and a page may have a character of its
own (a game, an invitation).

`<link rel="stylesheet" href="kohaku-gems">` in the head; nothing is loaded from
outside. Light and dark follow the user's theme, a finger gets larger controls, and
styles of yours after the link win. It has no script: what is pressed, opened or
sorted is yours to write.

## Page

```html
<main class="kg-page narrow">
  <header><h1>Book a table</h1></header>
  <div class="kg-cols" style="--kg-min:16rem">…</div>
</main>
```

`kg-page` for tables and cards, `narrow` for forms and reading. `kg-cols` puts as many
beside each other as fit, `kg-stack` below each other, `kg-row` in a line; `kg-end`
sends a thing to the end of it. A bare `h1`, `h2`, `p`, `a` is already right.
`kg-muted` and `kg-caption` are for words beside the point, `kg-clip` cuts a line that is
too long, `kg-prose` sets a text to read.

## Do and ask

```html
<div class="kg-acts"><button class="kg-btn main">Book</button><button class="kg-btn">Back</button></div>
<button class="kg-btn quiet small">Undo</button> <button class="kg-btn stop">Delete…</button>
<button class="kg-btn icon quiet" aria-label="Remove"><i class="kg-i kg-i-close"></i></button>
<div class="kg-field"><label for="n">Name</label><input class="kg-input" id="n"><p class="hint">We call you by it.</p></div>
<label class="kg-check"><input type="checkbox">Bread</label> <label class="kg-check"><input type="checkbox" role="switch">Sound</label>
<div class="kg-seg"><button aria-pressed="true">Day</button><button aria-pressed="false">Week</button></div>
<div class="kg-choices"><button class="kg-choice" aria-pressed="true">Ida</button><button class="kg-choice" aria-pressed="false">Bo</button></div>
<label class="kg-pick"><input type="radio" name="t"><b>17:30</b><span>4 tables free</span></label>
<input class="kg-slider" type="range" value="40" style="--at:40%">
```

One `main` for each decision. `seg` is one of a few, `choices` several at once, `pick`
one with a line of its own. A wrong field: `aria-invalid="true"` and `<p class="wrong">`
in the place of the hint. Set `--at` of a slider as it moves. A key on its button:
`<button class="kg-btn">Pause <kbd>P</kbd></button>`, which a finger does not see; a
sentence for each is `kg-keys` and `kg-touch`.

## Show

```html
<section class="kg-card"><header><h2>Who pays whom</h2><span class="kg-badge sage kg-end">settled</span></header>…</section>
<section class="kg-card flush"><header><h2>Expenses</h2></header><ul class="kg-list"><li class="kg-item"><span class="body"><span class="title">Ferry</span><span class="sub">Ida paid</span></span><b class="kg-num">90.00</b></li></ul></section>
<div class="kg-tally large"><span>Heat used<b>20 % less</b><small>139 MWh, before 174</small></span></div>
<div class="kg-table-wrap plain"><table class="kg-table holds"><thead><tr><th>Shop</th><th class="num">2026</th></tr></thead><tbody><tr><td class="name">Market</td><td class="num">510</td></tr></tbody></table></div>
<div class="kg-bars"><span>With it</span><i style="--at:100%"></i><b>20 %</b><span>Without</span><i style="--at:15%;--tone:var(--kg-mark-off)"></i><b>3 %</b></div>
<dl class="kg-facts"><dt>Table</dt><dd>3</dd></dl>
<details class="kg-fold"><summary>How it was counted</summary>…</details>
<div class="kg-note failed"><i class="kg-i kg-i-warning-alt"></i><span class="words">The amount is missing.</span></div>
<div class="kg-empty"><b>No booking yet</b><span>What you book stands here.</span></div>
<i class="kg-progress" style="--at:64%"></i> <i class="kg-wait"></i>
<dialog class="kg-float kg-dialog"><header><h3>Delete all?</h3></header><div class="in"><p>They cannot be brought back.</p></div><footer><button class="kg-btn">Keep</button><button class="kg-btn final">Delete</button></footer></dialog>
```

A table inside a text is `plain`. On a
phone a table that `holds` keeps its first column. `kg-note` is plain, `waits`,
`failed` or `done`; a badge `sage` (done), `amber` (waits), `coral` (failed),
`iolite` (chosen). Icons: ICON_NAMES.

## Your own drawing

Ground `--kg-canvas`, `--kg-card`; words `--kg-text`, `--kg-muted`; lines `--kg-line`,
`--kg-line-strong`. The first series of a chart is `--kg-mark-iolite`, then
`-aquamarine`, `-amber`, `-taaffeite`; what is only compared with is `-off`. Words in a
colour take `--kg-ink-…`, a tinted ground `--kg-wash-…`. Names of its lines:
`<div class="kg-legend"><span style="--tone:var(--kg-mark-iolite)">2026</span></div>`. Sizes `--kg-fs-h1`,
`-title`, `-body`, `-caption`; corners `--kg-radius-control`, `--kg-radius-card`.
""".replace(
    "ICON_NAMES",
    "`kg-i-` and add, arrow-down, arrow-left, arrow-right, arrow-up, calendar, caret-down, "
    "checkmark,\nchevron-down, chevron-left, chevron-right, chevron-up, close, copy, download, "
    "edit, filter,\nimage, information, list, locked, pause, play, redo, renew, save, search, "
    "send, settings,\nstar, subtract, time, trash-can, undo, user, view, warning-alt",
)

__all__ = ["GEMS_DOC", "GEMS_TOPIC"]
