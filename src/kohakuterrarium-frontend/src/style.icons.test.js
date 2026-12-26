// @vitest-environment node
/** Every icon a page asks for exists in the installed set, and UnoCSS sees its name. */

import { readdirSync, readFileSync } from "node:fs"
import { createRequire } from "node:module"
import { join, relative } from "node:path"
import { describe, expect, it } from "vitest"

import config from "../uno.config.js"

const ROOT = join(__dirname, "..")
const SETS = ["carbon", "ep"]
const NAME = new RegExp(`(?<![\\w-])i-(${SETS.join("|")})[-:]([a-z0-9]+(?:-+[a-z0-9]+)*)`, "g")

const icons = Object.fromEntries(
  SETS.map((set) => {
    const { icons, aliases = {} } = createRequire(import.meta.url)(
      `@iconify-json/${set}/icons.json`,
    )
    return [set, new Set([...Object.keys(icons), ...Object.keys(aliases)])]
  }),
)

const files = readdirSync(join(ROOT, "src"), { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isFile() && /\.(vue|js|css|html)$/.test(entry.name))
  .filter((entry) => !/\.test\.js$/.test(entry.name))
  .map((entry) => join(entry.parentPath ?? entry.path, entry.name))
const uses = files.flatMap((path) =>
  [...readFileSync(path, "utf8").matchAll(NAME)].map(([, set, name]) => ({
    path,
    file: relative(ROOT, path).replaceAll("\\", "/"),
    set,
    name,
  })),
)
const drawn = config.content.pipeline.include
const isScanned = ({ path }) => drawn.some((pattern) => pattern.test(path))

describe("icon names", () => {
  it("are found in the source", () => expect(uses.length).toBeGreaterThan(500))

  it("all exist", () => {
    const missing = uses.filter(({ set, name }) => !icons[set].has(name))
    expect(missing.map(({ file, set, name }) => `${file}: i-${set}-${name}`)).toEqual([])
  })

  it("are all in a file UnoCSS reads", () => {
    const seen = new Set(uses.filter(isScanned).map(({ set, name }) => `${set}-${name}`))
    const unseen = uses.filter(({ set, name }) => !seen.has(`${set}-${name}`))
    expect(unseen.map(({ file, set, name }) => `${file}: i-${set}-${name}`)).toEqual([])
  })

  it.each([
    "node_modules/library/index.js",
    "src/features/attention/store/useAttentionEffects.js",
    "src/features/chat/store/chat.js",
  ])("does not read class names from %s", (file) =>
    expect(isScanned({ path: join(ROOT, file) })).toBe(false),
  )
})
