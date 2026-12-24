import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import { usePaletteStore } from "./palette.js"

beforeEach(() => setActivePinia(createPinia()))

it("keeps one command of an id, the latest", () => {
  const store = usePaletteStore()
  store.register({ id: "x", label: "v1", handler: () => {} })
  store.register({ id: "x", label: "v2", handler: () => {} })
  expect(store.commands.map((c) => c.label)).toEqual(["v2"])
})

it("begins with what it was opened for and forgets it when it closes", () => {
  const store = usePaletteStore()
  store.openPalette("hello")
  expect([store.open, store.query]).toEqual([true, "hello"])
  store.closePalette()
  expect([store.open, store.query]).toEqual([false, ""])
})
