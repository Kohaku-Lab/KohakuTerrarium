# Website

The pages around the docs on terrarium.kohaku-lab.org. The docs and these pages are one
build of [kohaku-docs](https://github.com/Kohaku-Lab/Kohaku-Docs), set up in
`docs/docs.config.js` (`pages`, `redirects`, `site.nav`).

| Path | What |
|---|---|
| `src/pages.mjs` | every page, in every language |
| `src/pages/` | one module for each page: HTML from words and data |
| `src/words/` | the words, each in English, Traditional and Simplified Chinese |
| `src/data/release.json` | files, sizes and SHA-256 of the newest release |
| `src/client/`, `src/styles/` | browser scripts and styles, one of each for a page |
| `src/graph/` | the graph of creatures, channels and wires |
| `tools/release.mjs` | reads the newest release from GitHub into `release.json` |

```sh
npm install
npm run dev       # the whole site with live reload
npm run build     # into dist/, ready for Cloudflare Pages
npm run release   # after a release, then build
npm test          # builds and follows every link
```

Terminal and desktop app are two products: the one-line install is for `kt-ui` and
`kt serve`, the installers are the desktop app. No page mixes them.

`/install.sh` and `/install.ps1` redirect to the installers on the `manifests-stable`
release, so they never need a deploy.
