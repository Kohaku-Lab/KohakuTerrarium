# Website

The pages around the docs on terrarium.kohaku-lab.org. The docs and these pages are one
build of [kohaku-docs](https://github.com/Kohaku-Lab/Kohaku-Docs) 0.4, set up in
`docs.config.js` here: it takes the settings of the docs from `../docs/docs.config.js` and
adds the pages, the redirects, the menu and the sidebar in groups.

Cloudflare Pages publishes the public address from every push of `main`, and a preview of
other pushed branches. `../docs/docs.config.js` alone builds the docs without these pages;
a page added to its sidebar also goes into the one here, which `npm test` checks. The build
command is `npm run build` and nothing else; without the history of the repository it builds
the same pages without their dates and says so.

| Path | What |
|---|---|
| `src/pages.mjs` | every page, in every language |
| `src/pages/` | one module for each page: HTML from words and data |
| `src/menu.mjs` | the entries of the menu, for the bar of the site and the docs and for the end of a page |
| `src/words/` | the words, each in English, Traditional and Simplified Chinese; `whats-new/` has one file for each language |
| `src/data/release.json` | files, sizes and SHA-256 of the newest release |
| `src/data/managers.json` | the install lines of apt, dnf, winget and Homebrew |
| `src/data/teams.json`, `recordings.json` | the examples, from their recipes, and what was recorded of four of them |
| `src/data/replays.mjs` | what the examples play of the recordings: fewer steps, shorter sentences, the recorded order |
| `src/data/family.mjs` | the family tree: what each creature has and what is its own |
| `src/snippets/`, `src/data/printed.json` | the code on the front page, and what it prints |
| `src/data/measured.json` | the numbers of the table on the page about what is new, and their day |
| `src/data/terminal.json` | recorded terminal screens, cell by cell |
| `src/assets/spots/`, `src/data/spots.json` | places cut out of recorded screens, `NAME-THEME-LANGUAGE` at twice their size, and the size each is shown in |
| `src/assets/views/`, `src/assets/session/` | whole recorded screens for the page about what is new, with `-phone` or `-tablet` after the name for these devices |
| `src/client/`, `src/styles/` | browser scripts and styles, one of each for a page; `site.css` is shared |
| `src/graph/` | the graph: creatures, channels and wires, the terrariums around them and the water in them |
| `src/figures/` | who wears which look (`cast.mjs`), the figures and small animals that move, and the gems of the family tree |
| `src/assets/looks/`, `src/data/looks.json` | the pictures of the figures in the sizes of this site, and their timing |
| `tools/looks/make.py` | makes those from the pictures KT itself uses |
| `../art/creatures/` | the drawing in the README of the repository; no page uses it |
| `tools/snippets/` | runs that code |
| `tools/cards/`, `src/assets/cards/` | the pictures beside a shared link, and what makes them; a page without one of its own shows `home-*.png`, and `whats-new-*.png` is made together with the text of that page |
| `tools/history.mjs` | first step of `npm run build`: completes the history of a shallow clone, for the dates of the pages |
| `tools/release.mjs` | reads the newest release from GitHub into `release.json` |

```sh
npm install
npm run dev       # the whole site with live reload
npm run build     # into dist/, ready for Cloudflare Pages
npm run release   # after a release, then build
npm run snippets  # after a change of the code on the front page
npm test          # runs that code, builds and follows every link here
python tools/looks/make.py  # after a change of the pictures in KT
python tools/cards/make.py  # after a change of the headlines or of the looks
npm run test:snippets  # only the code; CI runs this
```

Terminal and desktop app are two products: the one-line install is for `kt` and
`kt serve`, the installers are the desktop app. No page mixes them.

`/install.sh` and `/install.ps1` redirect to the installers on the `manifests-stable`
release, so they never need a deploy. `/apt/` and `/rpm/` follow
`packaging/linux/repository/redirects.txt`: the packages of a release, and the index on the
`package-index` branch.

## Pages

- `/{lang}` is the front page: the two ways to install, the living graph, the examples in
  short with what keeps them going, how one installs, learns, makes and looks after them, the first piece of code for a
  developer, the family tree and a creature that writes a creature.
- `/{lang}/examples` has the eight examples, with a table of contents: a large picture of each, who is in it, how to start it.
- `/{lang}/examples/session` is one session from start to end: a timeline of the same story, then seven
  recorded moments, each told in words beside the place in KT where it happens.
- `/{lang}/download` has every file.
- `/{lang}/whats-new/3.0` is what 3.0 adds to 2.2.7, linked at the end of every page. `NEWS` in `src/menu.mjs`
  names the languages it is written in.
- `/{lang}/404` answers a wrong address below a language: Cloudflare Pages takes the nearest
  `404.html`. An address without a language gets the one of kohaku-docs, in English.

KT as a framework is on the site for developers, karyo.kohaku-lab.org: `FRAMEWORK` in `src/menu.mjs`. The menu, the front
page and the examples lead there, and so does the address `/{lang}/build`.

The menu holds pages only, never a place on a page. The bar marks the present page, and on a
page below another one the page above it.

## Installing, on the front page

`src/pages/install.mjs` shows one system at a time. A small script checks the visitor's own
system; without a script or with an unknown system both commands show and the app leads to
the list of files, and a phone gets its own part. The switch above it is plain radio buttons.

## The two themes, on the front page

Below the first screen the page follows what 3.0 is about. *They live on their own* (`#shelf`) has the examples
in short and four texts about what keeps creatures going. *Anyone can keep one* (`#see`) has five texts, from
installing to deciding; three have a cut-out: a proposal, a creature in Studio, and the number that computer and
phone both show. Both are in `src/pages/home/views.mjs`.

## Words first, and the place where it happens

On the front page and the session page the words lead. `src/pages/screens/spot.mjs` shows beside or below
them only the part of KT where the thing happens, never a whole window: one pixel of KT is one pixel here,
so its letters are read. A graph is shown whole, because it is the thing itself. The question that shows
on every device has the switch between devices.

## Headings

`src/styles/site.css` holds the three sizes of all pages: `--site-h1`, `--site-h2`, `--site-h3`. Only
the headline of the front page is larger.

## What is new

`src/pages/whats-new.mjs` puts everything new on one screen first, by area, each line a link to its place
below: a big area with a recorded moment, or an entry of the short lists. In the words of an area
`{place|words}` is such a place; `npm test` checks that the overview and the places are the same set.
The numbers of the table were measured on one computer, which the line below it says.

## A moment on each device

On the page about what is new, `src/pages/screens/scene.mjs` shows one recorded moment on a computer, a tablet, a phone or in the
terminal, whichever it was recorded on, with a switch when there is more than one. A visitor sees
their own device first. A choice holds for all scenes and pages and is kept in the browser. A moment
without the chosen device shows the visitor's own or the nearest to it
(`src/client/screens/kinds.mjs`); one that is about a device begins with that (`first`).

The frame keeps its height on a switch. On a wide page the smaller devices stand in the middle at
their real proportion; on a narrow page a wide picture is as high as a phone's, starts at the part
that matters (`at`) and moves sideways. Only the picture that is seen is loaded.

## The graph

A wide stage is one row from left to right: the leader, its team, a new creature or a second
terrarium at the right end. Channels stand between the creatures, a little above or below the row
when a wire is there already. A narrow stage is a zigzag from the top left. The places are in
`src/client/home/story.js` and `src/client/examples/team.js`. A sentence stands above its speaker.
The row is as wide as the install block above it. `World` marks a stage below `NARROW` pixels as
narrow, and from a certain radius on it draws the names larger. The radius, the glass and the
height of the stage in `src/styles/home.css` follow from the width. On a narrow stage a team that
is alone spreads over the whole height and draws together when there is more to show.

## Figures

A creature is a dragon girl, an axolotl is a sub-agent and a fish is a command in the background,
as in KT. A name has one look on all pages (`src/figures/cast.mjs`); one that a visitor adds gets a
look nobody on the stage has. A look says nothing about a config: in the family tree the gems below
a figure do. `kohaku` belongs to the owner of the project and is not among them.

A page starts with still pictures. A loop is fetched when its creature does something and is in
view, at most three of a stage move at once, and nothing moves with reduced motion, in a paused
story or for a visitor who saves data. When a creature moves, and for how long, is the code of KT
(`features/looks/play`).

## The line above the docs

`notices` in `docs.config.js` says which version the docs describe and links to the docs of the
release in `src/data/release.json`. Take it out when the version it announces is released.

## Pace

`src/graph/beats.js` sets every length: a sentence stays as long as it takes to read (five
Chinese characters or three other words a second) and two seconds more, a message takes 1.7
seconds along an edge, and one thing happens at a time. The story, the replays of the examples,
the creature that writes a creature and the timeline all take their lengths from it, and
`npm test` checks the first two. Each has a button that pauses it; it also rests while the
pointer or the keyboard is on it, and a chosen scene stays until the visitor goes on. On a
wide stage a sentence stands above its speaker and covers no name (`src/graph/bubble.js`), on a
narrow one in its own place at the top.

A scene of the story takes 8 to 16 seconds and the whole story about 65; a replay of an example
takes 25 to 50. To make one shorter, leave out a step or shorten a sentence; the pace stays.

## Snippets

The code on the front page is `src/snippets/ask.py`, shown as it is. `tools/snippets/run.py` runs it in a
temporary folder with a scripted model. It fails when the code does not run or prints something else than
`src/data/printed.json`, which the page shows; `npm run snippets` writes that file. It needs a Python with
KohakuTerrarium (`uv pip install -e ".[dev]"` in the repository) and kt-biome installed; `KT_PYTHON` names
that Python when it is not `python`. `npm test` runs it too.

Text is in the HTML; scripts add the moving pictures. With reduced motion the pictures
stand still. In the graphs a dot is a state (amber idle or waiting, aquamarine working),
in the family tree iolite is what a creature did not inherit.
