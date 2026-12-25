/**
 * Vite plugin that lets `index.html` ask for the shell of the device and the texts of its
 * language at once.
 *
 * The start loads the shell of a desktop or of a touch screen once it runs. These
 * hints, which hold only on a screen of that kind, bring it at the same time as the start.
 */

import { textsHint } from "../src/platform/i18n/spoken.js"
import { DESKTOP_MEDIA, TOUCH_MEDIA } from "../src/platform/device/shellRule.js"
import { SHELL_ROOTS } from "./vite-view-chunks.mjs"

const MEDIA = { touch: TOUCH_MEDIA, desk: DESKTOP_MEDIA }

/** The scripts of `bundle` that `chunks` bring. */
export function filesOf(bundle, chunks) {
  const files = new Set()
  const queue = [...chunks]
  while (queue.length) {
    const chunk = queue.pop()
    if (!chunk || files.has(chunk.fileName)) continue
    files.add(chunk.fileName)
    queue.push(...chunk.imports.map((name) => bundle[name]))
  }
  return files
}

/** The hints: for each kind of screen what its shell needs and the start does not bring. */
export function shellHints(bundle, base) {
  const chunks = Object.values(bundle).filter((one) => one.type === "chunk")
  const start = filesOf(
    bundle,
    chunks.filter((chunk) => chunk.isEntry),
  )
  return Object.entries(SHELL_ROOTS).flatMap(([kind, root]) => {
    const isRoot = (id) => id?.replaceAll("\\", "/").endsWith(root)
    // It may have a file of its own that only names the chunk it is in.
    const shell = chunks.filter(
      ({ moduleIds, facadeModuleId }) => isRoot(facadeModuleId) || moduleIds.some(isRoot),
    )
    return [...filesOf(bundle, shell)]
      .filter((file) => !start.has(file))
      .map((file) => ({
        tag: "link",
        injectTo: "head",
        attrs: {
          media: MEDIA[kind],
          rel: "modulepreload",
          crossorigin: "",
          href: base + file,
        },
      }))
  })
}

const CHARSET = '<meta charset="UTF-8" />'

/**
 * `html` with the script that asks for the texts of the first screen, before anything that
 * holds it up; as it is where English is all there is.
 */
export function withLanguageHint(html, bundle, base) {
  const files = Object.values(bundle).flatMap(({ name, fileName }) => {
    const language = /^texts-([a-z]{2}(?:-[A-Z]{2})?)$/.exec(name)?.[1]
    return language ? [[language, base + fileName]] : []
  })
  if (!files.length) return html
  if (!html.includes(CHARSET)) throw new Error("index.html does not begin with its charset")
  const script = `<script>${textsHint(Object.fromEntries(files))}</script>`
  return html.replace(CHARSET, () => `${CHARSET}\n    ${script}`)
}

export function firstShell() {
  let base = "/"
  return {
    name: "kt-first-shell",
    apply: "build",
    configResolved: (config) => void (base = config.base),
    transformIndexHtml: {
      order: "post",
      handler: (html, { bundle }) =>
        bundle
          ? { html: withLanguageHint(html, bundle, base), tags: shellHints(bundle, base) }
          : html,
    },
  }
}
