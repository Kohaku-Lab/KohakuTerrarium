# Website

The pages around the docs on terrarium.kohaku-lab.org. The docs and these pages are one
build of [kohaku-docs](https://github.com/Kohaku-Lab/Kohaku-Docs) 0.4, set up in
`docs.config.js` here: it takes the settings of the docs from `../docs/docs.config.js` and
adds the pages, the redirects, the menu and the sidebar in groups.

Cloudflare Pages publishes the public address from every push of `main`, and a preview of
other pushed branches. `../docs/docs.config.js` alone builds the docs without these pages;
a page added to its sidebar also goes into the one here, which `npm test` checks.

| Path | What |
|---|---|
| `src/pages.mjs` | every page, in every language |
| `src/pages/` | one module for each page: HTML from words and data |
| `src/words/` | the words, each in English, Traditional and Simplified Chinese |
| `src/data/release.json` | files, sizes and SHA-256 of the newest release |
| `src/data/teams.json`, `recordings.json` | the teams on the shelf, from their recipes, and what was recorded of four of them |
| `src/data/family.mjs` | the family tree: what each creature has and what is its own |
| `src/snippets/`, `src/data/printed.json` | the code on the build page, and what it prints |
| `src/data/terminal.json`, `src/assets/` | recorded screens: terminal cells and pictures |
| `src/client/`, `src/styles/` | browser scripts and styles, one of each for a page; `site.css` is shared |
| `src/graph/` | the graph: creatures, channels and wires, the jars around them and the water in them |
| `../art/creatures/` | draws the creatures; it knows nothing of this site |
| `tools/snippets/` | runs that code |
| `tools/cards/`, `src/assets/cards/` | the pictures beside a shared link, and what makes them |
| `tools/release.mjs` | reads the newest release from GitHub into `release.json` |

```sh
npm install
npm run dev       # the whole site with live reload
npm run build     # into dist/, ready for Cloudflare Pages
npm run release   # after a release, then build
npm run snippets  # after a change of the code on the build page
npm test          # runs that code, builds and follows every link
python tools/cards/make.py  # after a change of the headlines or of the drawing
npm run test:snippets  # only the code; CI runs this
```

Terminal and desktop app are two products: the one-line install is for `kt-ui` and
`kt serve`, the installers are the desktop app. No page mixes them.

`/install.sh` and `/install.ps1` redirect to the installers on the `manifests-stable`
release, so they never need a deploy.

## Pages

- `/{lang}` is the front page: the living graph, the shelf, the family tree, a creature that
  writes a creature, and the two ways to install.
- `/{lang}/session` is one session from start to end: a timeline of the same story, then six
  recorded moments on terminal, browser and phone.
- `/{lang}/build` is KT as a foundation: what stands on which layer, the body of a creature,
  code for eleven jobs, and the places that take one's own code.
- `/{lang}/download` has every file.

## Snippets

The code on `/build` is `src/snippets/`, shown as it is. `tools/snippets/run.py` runs every
piece in a temporary folder with a scripted model: Python in a process of its own, the
JavaScript against a real server, the MCP settings against a real MCP server. It fails when a
piece does not run or prints something else than `src/data/printed.json`, which the page
shows; `npm run snippets` writes that file. It needs a Python with KohakuTerrarium
(`uv pip install -e ".[dev]"` in the repository) and kt-biome installed; `KT_PYTHON` names
that Python when it is not `python`. `npm test` runs it too.

Text is in the HTML; scripts add the moving pictures. With reduced motion the pictures
stand still. In the graphs a colour is a state (amber idle or waiting, aquamarine working),
in the family tree iolite is what a creature did not inherit.
