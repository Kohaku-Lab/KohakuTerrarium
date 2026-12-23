import { existsSync, readFileSync, statSync } from "node:fs"
import { dirname, join } from "node:path"

import { expect, it } from "vitest"

import { CONTROLS, controlOf } from "@/features/pointing/controls"
import { DONE } from "@/features/pointing/pointing"

const NAMES = /data-control(?:-as)?="(?:[^"`]*`([^`$]*)\$\{|[^"]*?'([^']+)'|([^"`?]+)")/g

const IMPORT = /(?:\bfrom|\bimport)\s*\(?\s*["'`](@\/|\.{1,2}\/)([^"'`]+)["'`]/g
const SRC = join(process.cwd(), "src")

/** The text of every file the page loads, from `main.js` on; a component nobody uses is none. */
function filesOfPage() {
  const texts = new Map()
  const waiting = [join(SRC, "main.js")]
  while (waiting.length) {
    const file = waiting.pop()
    if (texts.has(file)) continue
    const text = readFileSync(file, "utf8")
    texts.set(file, text)
    for (const [, from, path] of text.matchAll(IMPORT)) {
      const base = from === "@/" ? join(SRC, path) : join(dirname(file), from, path)
      const found = [base, `${base}.js`, `${base}.vue`, join(base, "index.js")].find(
        (one) => /\.(js|vue)$/.test(one) && existsSync(one) && statSync(one).isFile(),
      )
      if (found) waiting.push(found)
    }
  }
  return [...texts].filter(([file]) => file.endsWith(".vue")).map(([, text]) => text)
}

function namesInPages() {
  return filesOfPage()
    .flatMap((text) => [...text.matchAll(NAMES)])
    .map((found) => found[1] || found[2] || found[3])
}

it("finds every listed control in a page, and lists every control of the pages", () => {
  const listed = Object.keys(CONTROLS)
  // `setup.value:key` written out is one of `setup.value:`.
  const inPages = namesInPages().map(
    (name) => listed.find((one) => CONTROLS[one] === controlOf(name)) || name,
  )
  expect([...new Set(inPages)].sort()).toEqual(listed.sort())
})

it("knows for every control where it is, what it does and what ends a step on it", () => {
  for (const [name, control] of Object.entries(CONTROLS)) {
    expect(control.place, name).toMatch(/^(settings|library|gems|admin)(\/|$)/)
    expect(DONE, name).toContain(control.done)
    expect(control.what, name).toBeTruthy()
    if (control.behind) expect(CONTROLS, name).toHaveProperty([control.behind])
  }
})
