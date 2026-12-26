/**
 * Vite plugin that lets `index.html` ask for the shell of the device and the texts of its
 * language at once.
 *
 * The start loads the shell of a desktop or of a touch screen once it runs. These
 * hints, which hold only on a screen of that kind, bring it at the same time as the start; a
 * script brings the other one where the user chose it.
 */

import { textsHint } from "../src/platform/i18n/spoken.js"
import {
  CHOSEN_LAYOUT,
  DESKTOP_MEDIA,
  SHELL_OF,
  TOUCH_MEDIA,
} from "../src/platform/device/shellRule.js"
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

/** The script that asks for the shell of the chosen layout, on a screen that would get the other one. */
export function chosenShellHint(tags) {
  const files = Object.fromEntries(
    Object.entries(MEDIA).map(([kind, media]) => [
      kind,
      [media, ...tags.filter(({ attrs }) => attrs.media === media).map(({ attrs }) => attrs.href)],
    ]),
  )
  return `(() => {
  let chosen = ""
  try {
    chosen = localStorage.getItem("${CHOSEN_LAYOUT}")
  } catch {}
  const [media, ...files] = ${JSON.stringify(files)}[${JSON.stringify(SHELL_OF)}[chosen]] || []
  if (!media || matchMedia(media).matches) return
  for (const file of files) {
    const hint = document.createElement("link")
    hint.rel = "modulepreload"
    hint.crossOrigin = ""
    hint.href = file
    document.head.append(hint)
  }
})()`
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
      handler: (html, { bundle }) => {
        if (!bundle) return html
        const shells = shellHints(bundle, base)
        const chosen = {
          tag: "script",
          injectTo: "head-prepend",
          children: chosenShellHint(shells),
        }
        return { html: withLanguageHint(html, bundle, base), tags: [chosen, ...shells] }
      },
    },
  }
}
