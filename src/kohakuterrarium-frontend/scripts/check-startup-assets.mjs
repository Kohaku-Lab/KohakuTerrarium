/**
 * Fails when index.html loads a chunk that belongs to a lazily opened
 * surface (a session, the touch screens, dialogs, the code editor, diagrams, graphs, the
 * terminal, the styles, texts and Element Plus parts of any of them),
 * loads more than the first screen is allowed, loads anything from another
 * host, or does not end its stylesheets with the utility classes, which must
 * win over component styles. The code editor may not come with a view either,
 * only once one opens.
 * Follows static imports from the entry script, so a chunk pulled in by
 * another startup chunk is found too.
 *
 * Usage: node scripts/check-startup-assets.mjs [distDir]
 */

import { readdirSync, readFileSync, statSync } from "node:fs"
import { dirname, join, posix } from "node:path"
import { fileURLToPath } from "node:url"

const LAZY = [
  "monaco-editor",
  "mermaid",
  "elk",
  "xterm",
  "vditor",
  "highlight",
  "vue-flow",
  "touch",
  "session",
  "page",
  "views",
  "dialogs",
  "element-dialogs",
  "element-page",
  "element-session",
  "element-views",
  "styles",
  "texts",
]
export const MAX_STARTUP_KB = 1400
const STATIC_IMPORT =
  /(?:^|[;}\s])(?:import|export)\s*(?:[^"'()]*?from\s*)?["'](\.{1,2}\/[^"']+\.js)["']/g

/** `files` and every script they import statically, relative to `dist`. */
function loadedWith(dist, files) {
  const seen = new Set()
  const queue = [...files]
  while (queue.length) {
    const file = queue.pop()
    if (seen.has(file)) continue
    seen.add(file)
    if (!file.endsWith(".js")) continue
    const code = readFileSync(join(dist, file), "utf8")
    for (const [, target] of code.matchAll(STATIC_IMPORT))
      queue.push(posix.join(posix.dirname(file), target))
  }
  return [...seen].sort()
}

/** Asset paths, relative to `dist`, that load before the app's first paint. */
export function startupAssets(dist) {
  const html = readFileSync(join(dist, "index.html"), "utf8")
  const listed = [...html.matchAll(/(?:src|href)="\/(assets\/[^"]+\.(?:js|css))"/g)]
  return loadedWith(
    dist,
    listed.map((m) => m[1]),
  )
}

/** The same for the chunks called `name`; `soon` is drawn right after, on every page. */
export function assetsOf(dist, name) {
  const parts = readdirSync(join(dist, "assets")).filter(
    (file) => file.startsWith(`${name}-`) && file.endsWith(".js"),
  )
  return loadedWith(
    dist,
    parts.map((name) => `assets/${name}`),
  )
}

/** The startup assets that belong to a lazily opened surface. */
export function lazyAtStartup(assets) {
  return assets.filter((file) => LAZY.some((name) => posix.basename(file).startsWith(name)))
}

/** Whether the utility classes come after every other stylesheet of the page. */
export function utilitiesLast(dist) {
  const html = readFileSync(join(dist, "index.html"), "utf8")
  const sheets = [...html.matchAll(/href="\/assets\/([^"]+\.css)"/g)].map((m) => m[1])
  return sheets.length > 0 && sheets.at(-1).startsWith("utilities-")
}

/** What the page itself loads from another host. */
export function foreignAssets(dist) {
  const html = readFileSync(join(dist, "index.html"), "utf8")
  return [...html.matchAll(/(?:src|href)="((?:https?:)?\/\/[^"]+)"/g)].map((m) => m[1])
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const here = dirname(fileURLToPath(import.meta.url))
  const dist = process.argv[2] || join(here, "../../kohakuterrarium/web_dist")
  const assets = startupAssets(dist)
  const wrong = lazyAtStartup([...new Set([...assets, ...assetsOf(dist, "soon")])])
  const bytes = assets.reduce((sum, file) => sum + statSync(join(dist, file)).size, 0)
  if (wrong.length) {
    console.error(`startup loads lazy chunks:\n  ${wrong.join("\n  ")}`)
    process.exit(1)
  }
  const editor = assetsOf(dist, "views").filter((file) => file.includes("/monaco-editor-"))
  if (editor.length) {
    console.error(`every view loads the code editor:\n  ${editor.join("\n  ")}`)
    process.exit(1)
  }
  const foreign = foreignAssets(dist)
  if (foreign.length) {
    console.error(`index.html loads from another host:\n  ${foreign.join("\n  ")}`)
    process.exit(1)
  }
  if (!utilitiesLast(dist)) {
    console.error("index.html does not load the utilities stylesheet last")
    process.exit(1)
  }
  if (bytes > MAX_STARTUP_KB * 1024) {
    console.error(`startup loads ${Math.round(bytes / 1024)} KB, more than ${MAX_STARTUP_KB} KB`)
    process.exit(1)
  }
  console.log(`startup assets: ${assets.length} files, ${Math.round(bytes / 1024)} KB`)
}
