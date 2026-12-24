/**
 * Vite plugin that lets `index.html` ask for the shell of the device at once.
 *
 * The start loads the shell of a desktop or of a touch screen once it runs. These
 * hints, which hold only on a screen of that kind, bring it at the same time as the start.
 */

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

export function firstShell() {
  let base = "/"
  return {
    name: "kt-first-shell",
    apply: "build",
    configResolved: (config) => void (base = config.base),
    transformIndexHtml: {
      order: "post",
      handler: (_html, { bundle }) => (bundle ? shellHints(bundle, base) : []),
    },
  }
}
