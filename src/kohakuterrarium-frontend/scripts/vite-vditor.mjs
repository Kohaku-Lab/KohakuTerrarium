/**
 * Vite plugin that gives the page the files Vditor loads while it runs: from the build, in a
 * folder with its version beside the scripts, and from the package for the development server.
 */

import { readdirSync, readFileSync, statSync } from "node:fs"
import { createRequire } from "node:module"
import { dirname, join, posix } from "node:path"

import { vditorFolder } from "../src/features/editor/vditorFolder.js"

const PACKAGE = createRequire(import.meta.url).resolve("vditor/package.json")
const ROOT = dirname(PACKAGE)
const { version } = JSON.parse(readFileSync(PACKAGE, "utf8"))

// Code, formulas and Mermaid are drawn by KT's own libraries (`features/editor/vditorParts.js`).
const SHIPPED = [
  "dist/css/content-theme/dark.css",
  "dist/css/content-theme/light.css",
  "dist/images/emoji",
  "dist/js/abcjs",
  "dist/js/echarts",
  "dist/js/flowchart.js",
  "dist/js/graphviz",
  "dist/js/highlight.js/third-languages.js",
  "dist/js/i18n",
  "dist/js/icons/ant.js",
  "dist/js/katex/mhchem.min.js",
  "dist/js/lute",
  "dist/js/markmap",
  "dist/js/plantuml",
  "dist/js/smiles-drawer",
]
// A mind map with a formula gets this to wait for fonts that the page already has.
const MARKMAP = "dist/js/markmap/markmap.min.js"
const FONT_LOADER = "https://cdn.jsdelivr.net/npm/webfontloader@1.6.28/webfontloader.js"
const TYPES = {
  css: "text/css",
  gif: "image/gif",
  js: "text/javascript",
  png: "image/png",
}

function within(path) {
  if (!statSync(join(ROOT, path)).isDirectory()) return [path]
  return readdirSync(join(ROOT, path)).flatMap((name) => within(posix.join(path, name)))
}

/** The names of the files that go with the page, as Vditor asks for them. */
export const vditorFiles = () => SHIPPED.flatMap(within)

/** The content of one of them. */
export function vditorFile(name) {
  const content = readFileSync(join(ROOT, name))
  if (name !== MARKMAP) return content
  const text = content.toString("utf8")
  if (!text.includes(FONT_LOADER)) throw new Error(`${name} has changed: what does it load?`)
  return text.replaceAll(FONT_LOADER, "data:text/javascript,")
}

export function vditor() {
  const folder = vditorFolder(version)
  return {
    name: "kt-vditor",
    generateBundle() {
      for (const name of vditorFiles())
        this.emitFile({
          type: "asset",
          fileName: `assets/${folder}/${name}`,
          source: vditorFile(name),
        })
    },
    configureServer(server) {
      const files = new Set(vditorFiles())
      server.middlewares.use((request, response, next) => {
        const name = request.url.split("?")[0].split(`/${folder}/`)[1]
        if (!files.has(name)) return next()
        response.setHeader("Content-Type", TYPES[name.split(".").at(-1)])
        response.end(vditorFile(name))
      })
    },
  }
}
