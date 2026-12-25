/**
 * Fails when index.html loads a chunk that belongs to a lazily opened
 * surface (a session, the screens of only one kind of device, dialogs, the
 * code editor, diagrams, graphs, the terminal, the styles, texts, icons and
 * Element Plus parts of any of them), loads more than the first screen of a
 * desktop or a phone is allowed, does not ask for the shell of both, loads
 * anything from another host, names a file the build does not have, or does not end its stylesheets with the utility
 * classes, which must win over component styles. The code editor may not come with a view
 * either, only once one opens.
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
  "desk",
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
  "icons",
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

// The other files of the build, as a script or the page names them; `./` goes with a relative base.
const NAMED = [
  /["'`/]assets\/([\w.-]+\.(?:js|css))["'`]/g,
  /["'`]\.\/([\w.-]+-[\w-]{10}\.(?:js|css))["'`]/g,
]
const ASSET = /(?:src|href)="\.?\/(assets\/[^"]+\.(?:js|css))"/

/** The scripts and sheets `index.html` loads, each with the kind of screen it is for, or "". */
function named(dist) {
  const html = readFileSync(join(dist, "index.html"), "utf8")
  return [...html.matchAll(/<[^>]+>/g)].flatMap(([tag]) => {
    const [, file] = ASSET.exec(tag) || []
    return file && !tag.includes(" data-later")
      ? [{ file, media: /\smedia="([^"]+)"/.exec(tag)?.[1] || "" }]
      : []
  })
}

/** Asset paths, relative to `dist`, that load before the app's first paint, whatever the screen. */
export function startupAssets(dist) {
  return loadedWith(
    dist,
    named(dist)
      .filter(({ media }) => !media)
      .map(({ file }) => file),
  )
}

/** What each kind of screen loads besides, by the media query it is asked for with. */
export function shellAssets(dist) {
  const shells = {}
  for (const { file, media } of named(dist)) if (media) (shells[media] ??= []).push(file)
  return shells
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
  const sheets = named(dist).filter(({ file, media }) => !media && file.endsWith(".css"))
  return sheets.length > 0 && posix.basename(sheets.at(-1).file).startsWith("utilities-")
}

/** The scripts and sheets the page or a script names that are not in the build. */
export function missingAssets(dist) {
  const there = new Set(readdirSync(join(dist, "assets")))
  const missing = new Set()
  for (const file of ["index.html", ...[...there].map((name) => `assets/${name}`)]) {
    if (!/\.(?:js|html)$/.test(file)) continue
    const code = readFileSync(join(dist, file), "utf8")
    for (const how of NAMED)
      for (const [, name] of code.matchAll(how)) if (!there.has(name)) missing.add(name)
  }
  return [...missing].sort()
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
  const sizeOf = (files) => files.reduce((sum, file) => sum + statSync(join(dist, file)).size, 0)
  const shells = Object.values(shellAssets(dist))
  const bytes = sizeOf(assets) + Math.max(0, ...shells.map(sizeOf))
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
  const missing = missingAssets(dist)
  if (missing.length) {
    console.error(`the build names files it does not have:\n  ${missing.join("\n  ")}`)
    process.exit(1)
  }
  if (!utilitiesLast(dist)) {
    console.error("index.html does not load the utilities stylesheet last")
    process.exit(1)
  }
  if (shells.length !== 2) {
    console.error("index.html does not ask for the shell of a desktop and of a touch screen")
    process.exit(1)
  }
  if (bytes > MAX_STARTUP_KB * 1024) {
    console.error(`startup loads ${Math.round(bytes / 1024)} KB, more than ${MAX_STARTUP_KB} KB`)
    process.exit(1)
  }
  console.log(`startup assets: ${assets.length} files, with a shell ${Math.round(bytes / 1024)} KB`)
}
