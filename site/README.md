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
| `src/words/` | the words, each in English, Traditional and Simplified Chinese |
| `src/coming.mjs` | the time before 3.0: the line above every page, the words beside what works only then, and what stands beside a candidate |
| `src/story/`, `src/assets/story/` | the page about what is new, one file for each language, with its styles and pictures; written by a script from sources outside of this folder |
| `src/assets/front/` | pictures of KT that only the front page has; its others are those of `docs/<language>/pictures`, `images/readme/page` and `src/assets/story` (`src/pages/home/pictures.mjs`) |
| `src/data/release.json` | files, sizes and SHA-256 of the newest release |
| `src/data/managers.json` | the install lines of apt, dnf, winget and Homebrew |
| `src/data/teams.json`, `recordings.json` | the examples, from their recipes, and what was recorded of four of them |
| `src/data/replays.mjs` | what the examples play of the recordings: fewer steps, shorter sentences, the recorded order |
| `src/data/family.mjs` | the family tree: what each creature has and what is its own |
| `src/snippets/`, `src/data/printed.json` | the code on the front page, and what it prints |
| `src/data/terminal.json` | recorded terminal screens, cell by cell |
| `src/assets/spots/`, `src/data/spots.json` | places cut out of recorded screens, `NAME-THEME-LANGUAGE` at twice their size, and the size each is shown in |
| `src/client/`, `src/styles/` | browser scripts and styles, one of each for a page; `site.css` is shared |
| `src/graph/` | the graph: creatures, channels and wires, the terrariums around them and the water in them |
| `src/figures/` | who wears which look (`cast.mjs`), the figures and small animals that move, and the gems of the family tree |
| `src/assets/looks/`, `src/data/looks.json` | the pictures of the figures in the sizes of this site, and their timing |
| `tools/looks/make.py` | makes those from the pictures KT itself uses |
| `../art/creatures/` | the drawing in the README of the repository; no page uses it |
| `tools/snippets/` | runs that code |
| `tools/cards/`, `src/assets/cards/` | the pictures beside a shared link, and what makes them; a page without one of its own shows `home-*.png`, and `whats-new-*.png` comes with the story |
| `tools/history.mjs` | first step of `npm run build`: completes the history of a shallow clone, for the dates of the pages |
| `functions/get/`, `src/get/` | `/get/`: the release lists, installers, marketplace and packages as they are at GitHub now, for KT on a computer that does not reach GitHub |
| `tools/get.mjs` | last step of `npm run build`: a copy of the same files, for when GitHub does not answer the function |
| `tools/release.mjs` | reads the newest release from GitHub into `release.json` |

```sh
npm install
npm run dev       # the whole site with live reload
npm run build     # into dist/, ready for Cloudflare Pages
npm run release   # after a release, then build
npm run release -- --candidate   # after a candidate (3.0.0rc1), then build
npm run release -- --candidate --without-mac   # while its macOS files are still to come: the site says so until the next call finds them
npm run snippets  # after a change of the code on the front page
npm test          # runs that code, builds and follows every link here; CI does this too
python tools/looks/make.py  # after a change of the pictures in KT
python tools/cards/make.py  # after a change of the headlines or of the looks
npm run test:snippets  # only the code
```

Terminal and desktop app are two products: the one-line install is for `kt` and
`kt serve`, the installers are the desktop app. No page mixes them.

`/install.sh` and `/install.ps1` redirect to `/get/releases/stable/`; while `release.json`
holds a candidate, to `/get/releases/beta/`. `/get/` is a Pages Function, which Cloudflare puts
online with the site: it asks GitHub at most every five minutes, so neither a release nor a new
package needs a deploy. It hands on only what `src/get/places.mjs` and the marketplace name. `/apt/` and `/rpm/` follow
`packaging/linux/repository/redirects.txt`: the packages of a release, and the index on the
`package-index` branch.

## Pages

- `/{lang}` is the front page: the two ways to install, the living graph, KT in large pictures, its areas by name
  (each leads to its heading in `docs/<language>/whats-in-kt.md`), the examples in short, what KT works with, how one
  installs, learns, makes and looks after creatures, and one section for developers with the first piece of code and the
  family tree.
- `/{lang}/examples` has the eight examples, with a table of contents: a large picture of each, who is in it, how to start it.
- `/{lang}/examples/session` is one session from start to end: a timeline of the same story, then seven
  recorded moments, each told in words beside the place in KT where it happens.
- `/{lang}/download` has every file.
- `/{lang}/whats-new/3.0` is the story of 3.0 and, at `#all`, every change since 2.2.7. `NEWS` in `src/menu.mjs`
  names the languages it is written in. The menu of the others leads to the first of these and says so, and
  their own address redirects there.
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

The front page shows whole windows below the graph (`src/pages/home/looks.mjs`), and a phone gets a closer picture of each.
Beside one stands only what it cannot show: what one can do there, with its key, its number or its limit.
Everywhere else on it, and on the session page, the words lead. `src/pages/screens/spot.mjs` shows beside or below
them only the part of KT where the thing happens, never a whole window: one pixel of KT is one pixel here,
so its letters are read. A graph is shown whole, because it is the thing itself. The question that shows
on every device has the switch between devices.

## Headings

`src/styles/site.css` holds the three sizes of all pages: `--site-h1`, `--site-h2`, `--site-h3`. Only
the headline of the front page is larger.

## The story of 3.0

`src/story/<language>.html`, `src/story/story.css` and `src/assets/story/` are written by a script from the sources of
the story. Never edit them here: the next build writes them anew. The three languages share the styles, so they are
built together. Every rule of the styles stands
below `.story`. `{{name}}` in the text is a picture of `src/assets/story/`, and `<span class="until">` holds a sentence
that the page leaves out once 3.0 is released. An entry between `<!--from-->` and `<!--/from-->` is not in a candidate of
3.0: the page shows it from the release on.

## A moment on each device

On the session page `src/client/screens/` shows the question on a computer, a tablet, a phone or in the terminal.
A choice holds for the next visit too and is kept in the browser. Without one the scene begins with the device it
is about.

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

## Before 3.0 is released

The pages describe 3.0. As long as `src/data/release.json` holds an older release, every page begins with a line that
says so and links to the docs of that release, and a command that works only from 3.0 on has a few words beside it
(`mark` in `src/coming.mjs`). `npm run release` after the release of 3.0 reads it from GitHub, and all of this is gone
with the next build.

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
