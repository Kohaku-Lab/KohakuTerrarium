/**
 * Which folder may import which, and how large a folder may be. `structure.json` holds the order: a
 * folder imports its own files and those of the folders before it. `large` and `alone` name the
 * folders of more than 20 files or of one, each with the reason.
 */

import { readdirSync, readFileSync } from "node:fs"
import { dirname, join, normalize, resolve } from "node:path"

import { expect, it } from "vitest"

import structure from "./structure.json"

const ROOT = resolve(import.meta.dirname)
const MOST = 20
const ALIAS = { "@kohakuterrarium/chat-ui": "public/chat/index.js" }

const FROM = /^\s*(?:import|export)\s+(?:[\w*{}\s,$]+?\s+from\s+)?["']([^"'\n]+)["']/gm
const LATER = /\bimport\(\s*(?:\/\*.*?\*\/\s*)?["']([^"'\n]+)["']/gs
const STYLE = /@import\s+(?:url\()?["']([^"'\n]+)["']|<style[^>]*\ssrc=["']([^"'\n]+)["']/g

const posix = (path) => path.replaceAll("\\", "/")
const isTest = (file) => /\.test\.|(^|\/)(testing|__tests__)\//.test(file)

const texts = new Map(
  readdirSync(ROOT, { recursive: true })
    .map(posix)
    .filter((file) => /\.(js|vue|css)$/.test(file) && !isTest(file))
    .map((file) => [file, readFileSync(join(ROOT, file), "utf8")]),
)

/** The file that `name` means in `file`; null for a library. */
function meant(file, name) {
  const plain = ALIAS[name] || name.split("?")[0]
  const path = plain.startsWith("@/")
    ? plain.slice(2)
    : plain.startsWith(".")
      ? posix(normalize(join(dirname(file), plain)))
      : plain
  return ["", ".js", ".vue", "/index.js"].map((end) => path + end).find((one) => texts.has(one))
}

const found = (file, pattern) =>
  [...texts.get(file).matchAll(pattern)]
    .map((match) => meant(file, match[1] || match[2]))
    .filter((other) => other && other !== file)
const files = [...texts.keys()].sort()
const now = new Map(files.map((file) => [file, [...found(file, FROM), ...found(file, STYLE)]]))
const all = files.flatMap((file) =>
  [...new Set([...now.get(file), ...found(file, LATER)])].map((other) => [file, other]),
)

const { order, large, alone } = structure
/** The longest entry of the order that holds `file`; files beside `main.js` may import everything. */
const START = "(start)"
function floorOf(file) {
  if (!file.includes("/")) return START
  const holds = order.filter((floor) => file.startsWith(`${floor}/`))
  return holds.sort((a, b) => b.length - a.length)[0] || null
}
const height = (floor) => (floor === START ? order.length : order.indexOf(floor))
const short = (floor) => floor.replace("features/", "")

it("has a place in the order for every folder", () => {
  const lost = files.filter((file) => !floorOf(file)).map((file) => dirname(file))
  expect([...new Set(lost)], "give the folder a place in `order` of src/structure.json").toEqual([])
  const empty = order.filter((floor) => !files.some((file) => floorOf(file) === floor))
  expect(empty, "these folders of src/structure.json are not there").toEqual([])
})

it("imports only what stands before it in the order", () => {
  const wrong = all.flatMap(([file, other]) => {
    const [mine, theirs] = [floorOf(file), floorOf(other)]
    if (!mine || !theirs || height(theirs) <= height(mine)) return []
    return `${file} imports ${other},
but ${short(theirs)} stands above ${short(mine)}.
  Do several features ask for it and it draws nothing?   Move it to state/.
  Does it draw something several features show?           Give it a feature of its own, below both.
  Does ${short(mine)} only have to show it?   Let the caller pass it in.
  Order: src/structure.json`
  })
  expect(wrong.join("\n\n")).toBe("")
})

it("imports in no circle", () => {
  const left = new Map(now)
  // What imports nothing that is left is in no circle, and then no longer in the way of others.
  for (let before = -1; before !== left.size; ) {
    before = left.size
    for (const [file, others] of left)
      if (!others.some((other) => left.has(other))) left.delete(file)
  }
  const circles = [...left].map(
    ([file, others]) => `${file} -> ${others.filter((other) => left.has(other)).join(", ")}`,
  )
  expect(circles, "these files import each other or what does").toEqual([])
})

it("keeps the state apart from what draws it, and the public parts for other apps", () => {
  expect(files.filter((file) => file.startsWith("state/") && file.endsWith(".vue"))).toEqual([])
  const inside = all.filter(
    ([file, other]) => floorOf(other) === "public" && floorOf(file) !== "public",
  )
  expect(inside.map((pair) => pair.join(" imports "))).toEqual([])
})

it("has folders one can take in at a glance", () => {
  const sizes = {}
  for (const file of files)
    if (file.includes("/")) sizes[dirname(file)] = (sizes[dirname(file)] || 0) + 1
  const folders = Object.keys(sizes)
  const holds = (folder) => folders.some((other) => other.startsWith(`${folder}/`))
  const tooLarge = folders.filter((folder) => sizes[folder] > MOST)
  const single = folders.filter((folder) => sizes[folder] === 1 && !holds(folder))
  const hint = (name) =>
    `split it by subject, or give the reason in \`${name}\` of src/structure.json`
  expect(
    tooLarge.filter((folder) => !large[folder]),
    hint("large"),
  ).toEqual([])
  expect(
    single.filter((folder) => !alone[folder]),
    hint("alone"),
  ).toEqual([])
  const settled = [...Object.keys(large), ...Object.keys(alone)]
  const old = settled.filter((folder) => !tooLarge.includes(folder) && !single.includes(folder))
  expect(old, "these entries of src/structure.json are no longer needed").toEqual([])
})
