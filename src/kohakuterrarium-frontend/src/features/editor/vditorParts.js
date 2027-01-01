/**
 * What the formatted view of a Markdown file draws with: Vditor's own files, which
 * `scripts/vite-vditor.mjs` puts into the build, and KT's libraries for code, formulas and
 * Mermaid diagrams. All of it comes from KT; a file's own pictures and videos come from where
 * the file says, and PlantUML diagrams are drawn elsewhere once asked for (`plantuml.js`).
 */

import hljs from "highlight.js"
import { version } from "vditor/package.json"

import "@/features/markdown/code/code-theme.css"
import { renderMermaid } from "@/features/markdown/code/mermaidRender.js"
import { katex } from "@/features/markdown/mathParts.js"
import { plantumlEncoder } from "./plantuml.js"
import { vditorFolder } from "./vditorFolder.js"

/** Where Vditor finds its files. */
export const VDITOR_FILES = new URL(vditorFolder(version), import.meta.url).href

/** The name Vditor has for a language of the page. */
export const VDITOR_WORDS = {
  en: "en_US",
  de: "de_DE",
  ja: "ja_JP",
  ko: "ko_KR",
  "zh-CN": "zh_CN",
  "zh-TW": "zh_TW",
}

/** The elements by which Vditor knows that a library of its own is there, each with its file. */
export const FROM_KT = {
  vditorHljsScript: "highlight.js/highlight.min.js",
  vditorKatexScript: "katex/katex.min.js",
  vditorKatexStyle: "katex/katex.min.css",
  vditorMermaidScript: "mermaid/mermaid.min.js",
  vditorPlantumlScript: "plantuml/plantuml-encoder.min.js",
}
// Its colours of code would replace those of every code on the page.
const COLOURS = `${VDITOR_FILES}/dist/js/highlight.js/styles/github.min.css`

const mermaid = {
  initialize() {},
  async render(id, source) {
    try {
      return { svg: await renderMermaid(source, document) }
    } catch (error) {
      const why = document.createElement("small")
      why.textContent = error.message
      return { svg: why.outerHTML }
    }
  },
}

function mark(id, href = "") {
  if (document.getElementById(id)) return
  const place = document.createElement(href ? "link" : "meta")
  place.id = id
  if (href) place.setAttribute("href", href)
  document.head.append(place)
}

/** Give Vditor KT's libraries, before the first editor is made. */
export function lendParts() {
  for (const [name, part] of Object.entries({ hljs, katex, mermaid, plantumlEncoder }))
    // The library for mind maps has an older KaTeX in it and would put that here.
    Object.defineProperty(window, name, { configurable: true, get: () => part, set() {} })
  // That library also brings Prism, which would take the colours from all code on the page.
  window.Prism ??= { manual: true }
  for (const id of Object.keys(FROM_KT)) mark(id)
  mark("vditorHljsStyle", COLOURS)
}
