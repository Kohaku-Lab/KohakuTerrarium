import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"

import { expect, it } from "vitest"

/** The surface classes load after the utilities, so of two on one element theirs is drawn. */
const COLOR =
  "(?:iolite|amber|coral|sage|aquamarine|taaffeite|sapphire|warm|white|black|transparent)"
const DRAWN = [
  { by: /^kt-v2-(line|edge|card)$/, lost: new RegExp(`^border-${COLOR}`) },
  { by: /^kt-v2-(line|edge|b|card)$/, lost: /^border-(dashed|dotted|double|none)$/ },
  { by: /^kt-v2-(card|panel|canvas|float|chrome)$/, lost: new RegExp(`^bg-${COLOR}`) },
]
/** Files of the graph, which is drawn by rules of its own. */
const SKIPPED = /graph/

const files = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return files(path)
    return name.endsWith(".vue") ? [path] : []
  })

/** Per tag: the classes it always has, then those of each written choice, without `else` ones. */
function lostIn(source) {
  const lost = []
  const template = source.split(/<script\b/)[0]
  for (const [tag] of template.matchAll(/<[a-z][\w-]*\s(?:"[^"]*"|[^">])*>/gi)) {
    const fixed = (/\sclass="([^"]*)"/.exec(tag)?.[1] ?? "").split(/\s+/)
    const choices = [...(/\s:class="([^"]*)"/.exec(tag)?.[1] ?? "").matchAll(/'([^']*)'/g)]
    for (const words of [[], ...choices.map(([, text]) => text.split(/\s+/))]) {
      const all = [...fixed, ...words]
      for (const { by, lost: utility } of DRAWN) {
        if (!all.some((word) => by.test(word))) continue
        lost.push(...all.filter((word) => utility.test(word)))
      }
    }
  }
  return [...new Set(lost)]
}

it("no element has a colour or line that its surface class draws over", () => {
  const found = files("src")
    .filter((path) => !SKIPPED.test(path))
    .flatMap((path) =>
      lostIn(readFileSync(path, "utf8")).map((word) => `${relative("src", path)}: ${word}`),
    )
  expect(found, "write it with ! or leave the surface class out").toEqual([])
})
