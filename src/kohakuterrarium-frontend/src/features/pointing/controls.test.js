import { readdirSync, readFileSync } from "node:fs"
import { join } from "node:path"

import { expect, it } from "vitest"

import { CONTROLS, controlOf } from "@/features/pointing/controls"
import { DONE } from "@/features/pointing/pointing"

const NAMES = /data-control(?:-as)?="(?:[^"`]*`([^`$]*)\$\{|[^"]*?'([^']+)'|([^"`?]+)")/g

function namesInPages(folder = join(process.cwd(), "src")) {
  return readdirSync(folder, { recursive: true })
    .filter((file) => file.endsWith(".vue"))
    .flatMap((file) => [...readFileSync(join(folder, file), "utf8").matchAll(NAMES)])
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
