/**
 * Vite plugin that keeps the icons the first screen does not draw out of its stylesheet.
 *
 * Every icon is a picture inside the utilities sheet. Those whose class no script of the
 * first screen names go to a sheet `icons-…`. `index.html` names it as one that is needed
 * later, right before the utilities, and `platform/pageVersion/laterIcons.js` loads it.
 * Scripts that name the utilities get the name of the smaller sheet.
 */

import { posix } from "node:path"

import { filesOf } from "./vite-first-shell.mjs"
import { FIRST_SCREEN } from "./vite-view-chunks.mjs"

const ICON_RULE = /^\.i-[\w-]+(?:,\.i-[\w-]+)*\{/
const ICON_NAME = /\bi-[a-z][\w-]*/g
const SHEET = /(?:^|\/)utilities-[^/]+\.css$/

/** The rules of a minified stylesheet that stand by themselves, in their order. */
function rulesOf(css) {
  const rules = []
  let depth = 0
  let start = 0
  for (const { 0: brace, index } of css.matchAll(/"(?:[^"\\]|\\.)*"|[{};]/g)) {
    if (brace === "{") depth++
    else if (brace === "}") depth--
    else if (brace !== ";") continue
    if (depth || brace === "{") continue
    rules.push(css.slice(start, index + 1))
    start = index + 1
  }
  return [...rules, css.slice(start)]
}

/** `css` in two parts: `later` holds the icons `code` does not name, `first` everything else. */
export function partIcons(css, code) {
  const named = new Set(code.match(ICON_NAME))
  const parts = { first: "", later: "" }
  for (const rule of rulesOf(css)) {
    const icons = ICON_RULE.test(rule) ? rule.split("{")[0].match(ICON_NAME) : []
    const later = icons.length > 0 && !icons.some((name) => named.has(name))
    parts[later ? "later" : "first"] += rule
  }
  return parts
}

/** The code of every script the first screen starts from. */
function firstCode(bundle) {
  const isRoot = (id) =>
    FIRST_SCREEN.some((path) => id.replaceAll("\\", "/").endsWith(`/src${path}`))
  const chunks = Object.values(bundle).filter(
    (one) => one.type === "chunk" && one.moduleIds.some(isRoot),
  )
  return [...filesOf(bundle, chunks)].map((name) => bundle[name].code).join("\n")
}

/** `html` with the sheet `old` replaced by `first`, after a line that names `later`. */
export function namePage(html, old, first, later) {
  const link = new RegExp(`<link[^>]*href="([^"]*)${old}"[^>]*>`)
  return html.replace(link, (tag, base) => {
    const hint = `<link rel="prefetch" as="style" crossorigin data-later href="${base}${later}">`
    return `${hint}\n    ${tag.replace(old, first)}`
  })
}

export function laterIcons() {
  return {
    name: "kt-later-icons",
    apply: "build",
    enforce: "post",
    generateBundle: {
      order: "post",
      handler(_options, bundle) {
        const page = bundle["index.html"]
        const old = Object.keys(bundle).find((name) => SHEET.test(name))
        if (!page || !old) this.error("the page or its utilities sheet is not in the build")
        const { first, later } = partIcons(String(bundle[old].source), firstCode(bundle))
        const put = (name, source) =>
          this.getFileName(this.emitFile({ type: "asset", name, source }))
        const names = [put("utilities.css", first), put("icons.css", later)]
        page.source = namePage(String(page.source), old, ...names)
        if (!page.source.includes(names[1])) this.error(`index.html does not name ${old}`)
        // With a base of its own a script names a sheet without its folder.
        const [was, now] = [old, names[0]].map((name) => posix.basename(name))
        for (const one of Object.values(bundle))
          if (one.type === "chunk") one.code = one.code.replaceAll(was, now)
        delete bundle[old]
      },
    },
  }
}
