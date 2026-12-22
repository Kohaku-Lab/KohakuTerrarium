/**
 * Fails when index.html loads a chunk that belongs to a lazily opened
 * surface: the code editor, diagrams, graph layout or the terminal.
 * Follows static imports from the entry script, so a chunk pulled in by
 * another startup chunk is found too.
 *
 * Usage: node scripts/check-startup-assets.mjs [distDir]
 */

import { readFileSync, statSync } from "node:fs"
import { dirname, join, posix } from "node:path"
import { fileURLToPath } from "node:url"

const LAZY = ["monaco-editor", "mermaid", "elk", "xterm", "vditor"]
const STATIC_IMPORT =
  /(?:^|[;}\s])(?:import|export)\s*(?:[^"'()]*?from\s*)?["'](\.{1,2}\/[^"']+\.js)["']/g

/** Asset paths, relative to `dist`, that load before the app's first paint. */
export function startupAssets(dist) {
  const html = readFileSync(join(dist, "index.html"), "utf8")
  const listed = [...html.matchAll(/(?:src|href)="\/(assets\/[^"]+\.(?:js|css))"/g)].map(
    (m) => m[1],
  )
  const seen = new Set()
  const queue = [...listed]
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

/** The startup assets that belong to a lazily opened surface. */
export function lazyAtStartup(assets) {
  return assets.filter((file) => LAZY.some((name) => posix.basename(file).startsWith(name)))
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const here = dirname(fileURLToPath(import.meta.url))
  const dist = process.argv[2] || join(here, "../../kohakuterrarium/web_dist")
  const assets = startupAssets(dist)
  const wrong = lazyAtStartup(assets)
  const bytes = assets.reduce((sum, file) => sum + statSync(join(dist, file)).size, 0)
  if (wrong.length) {
    console.error(`startup loads lazy chunks:\n  ${wrong.join("\n  ")}`)
    process.exit(1)
  }
  console.log(`startup assets: ${assets.length} files, ${Math.round(bytes / 1024)} KB`)
}
