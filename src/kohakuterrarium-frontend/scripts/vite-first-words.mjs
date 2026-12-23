/**
 * Which texts the first screen can ask for.
 *
 * The first screen is what `main.js` and the views drawn at once import
 * statically. A text belongs to it when its key, or a beginning of its key that
 * ends at a dot or before a `${`, is written in one of those files.
 */

import { existsSync, readFileSync, statSync } from "node:fs"
import { fileURLToPath } from "node:url"

import { parseAst } from "vite"

const SRC = fileURLToPath(new URL("../src", import.meta.url)).replaceAll("\\", "/")
const TEXTS = [`${SRC}/platform/i18n/locales/`, `${SRC}/features/session/model/strings/`]
const SCRIPT = /<script\b[^>]*>([\s\S]*?)<\/script>/g
const WRITTEN = /["'`]([\w-]+(?:\.[\w-]*)+)(["'`]|\$\{)/g

/** Whether a module is ours and may ask for texts, by its id in the build. */
export const asksForTexts = (file) =>
  file.startsWith(`${SRC}/`) &&
  /\.(?:js|vue)$/.test(file) &&
  !TEXTS.some((dir) => file.startsWith(dir))

function resolved(name, from) {
  if (!/^(?:@\/|\.)/.test(name) || name.includes("?")) return null
  const base = name.startsWith("@/")
    ? `${SRC}/${name.slice(2)}`
    : new URL(name, `file:///${from.replace(/^\//, "")}`).pathname.slice(
        SRC.startsWith("/") ? 0 : 1,
      )
  return ["", ".js", ".vue", "/index.js"]
    .map((end) => decodeURI(base) + end)
    .find((file) => existsSync(file) && statSync(file).isFile())
}

function importsOf(code, file) {
  const scripts = file.endsWith(".vue") ? [...code.matchAll(SCRIPT)].map((m) => m[1]) : [code]
  return scripts.flatMap((script) =>
    parseAst(script)
      .body.filter((node) => /^(?:Import|Export(?:Named|All))Declaration$/.test(node.type))
      .flatMap((node) => node.source?.value ?? []),
  )
}

/** File → source, for `roots` (paths under `src`) and all they import statically. */
export function sourcesOf(roots) {
  const found = new Map()
  const queue = roots.map((root) => SRC + root)
  while (queue.length) {
    const file = queue.pop()
    if (found.has(file) || !asksForTexts(file)) continue
    const code = readFileSync(file, "utf8")
    found.set(file, code)
    for (const name of importsOf(code, file)) {
      const next = resolved(name, file)
      if (next) queue.push(next)
    }
  }
  return found
}

/** A test for the keys that `sources`, the code of some files, can ask for. */
export function keysAskedFor(sources) {
  const whole = new Set()
  const beginnings = new Set()
  for (const code of sources)
    for (const [, text, end] of code.matchAll(WRITTEN))
      if (end === "${" || text.endsWith(".")) beginnings.add(text)
      else whole.add(text)
  const open = [...beginnings]
  return (key) => {
    if (whole.has(key) || open.some((text) => key.startsWith(text))) return true
    for (let dot = key.lastIndexOf("."); dot > 0; dot = key.lastIndexOf(".", dot - 1))
      if (whole.has(key.slice(0, dot))) return true
    return false
  }
}
