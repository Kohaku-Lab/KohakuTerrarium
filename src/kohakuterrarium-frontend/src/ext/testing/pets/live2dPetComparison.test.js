// @vitest-environment node
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { JSDOM } from "jsdom"
import { expect, it, vi } from "vitest"
import {
  fishInteraction,
  readView,
  manifestPath,
  VIEW_KEY,
} from "../../../../../../examples/packages/live2d_pet/ui/profiles.js"
import {
  readSelection,
  STATE_KEY,
} from "../../../../../../examples/packages/live2d_pet/ui/interaction.js"

import { setupComparison } from "../../../../../../examples/packages/live2d_pet/ui/comparison.js"
import { models } from "../../../../../../examples/packages/live2d_pet/ui/models/index.js"

const root = resolve("../../examples/packages/live2d_pet")
const storage = () => new JSDOM("", { url: "http://localhost" }).window.sessionStorage

it("isolates model selections, rejects unknown presets and drops unsupported sleep/expressions", () => {
  const store = storage()
  store.setItem(VIEW_KEY, JSON.stringify({ model: "deepseek", quality: "high" }))
  expect(readView(store)).toEqual({ model: "deepseek", quality: "high" })
  expect(readView(store, "?pet=dragon&quality=standard")).toEqual({
    model: "dragon",
    quality: "standard",
  })
  expect(readView(store, "?pet=../../other&quality=../bad")).toEqual({
    model: "dragon",
    quality: "high",
  })
  expect(() => manifestPath({ model: "deepseek", quality: "high" })).toThrow("导入")
  expect(manifestPath({ model: "deepseek", quality: "../bad" }, "/private/version/")).toBe(
    "/private/version/high.model3.json",
  )
  store.setItem(STATE_KEY, JSON.stringify({ version: 1, motion: "Sleep", expressions: ["抬手"] }))
  expect(readSelection(store, fishInteraction)).toBeNull()
  store.setItem(
    fishInteraction.key,
    JSON.stringify({ version: 1, motion: "Sleep", expressions: ["抬手", "脸红", "脸红"] }),
  )
  expect(readSelection(store, fishInteraction)).toEqual({ motion: "Idle", expressions: ["脸红"] })
  store.setItem(VIEW_KEY, "invalid")
  expect(readView(store)).toEqual({ model: "dragon", quality: "high" })
})

it("requests host navigation when a quality button is clicked inside an old signed frame", () => {
  const host = new JSDOM(
    '<iframe src="/api/ext/demo/ui/EXPIRED/stage.html?pet=deepseek&quality=high"></iframe>',
    { url: "http://localhost/" },
  )
  const child = host.window.document.querySelector("iframe").contentWindow
  child.document.write(readFileSync(`${root}/ui/stage.html`, "utf8"))
  const send = vi.spyOn(host.window, "postMessage")
  vi.stubGlobal("window", child)
  vi.stubGlobal("document", child.document)
  vi.stubGlobal("location", child.location)
  models.custom = { ...models.dragon, id: "custom", name: "Custom model" }
  try {
    setupComparison(child.sessionStorage, false)
    child.document.querySelector('[data-quality="standard"]').click()
    expect(send).toHaveBeenCalledWith(
      { type: "kt-live2d-navigate", model: "deepseek", quality: "standard" },
      "http://localhost",
    )
    expect(child.location.href).toContain("/EXPIRED/")
    expect(JSON.parse(child.sessionStorage.getItem(VIEW_KEY))).toEqual({
      model: "deepseek",
      quality: "standard",
    })
    const custom = child.document.querySelector('[data-pet="custom"]')
    expect(custom).not.toBeNull()
    custom.click()
    expect(send).toHaveBeenLastCalledWith(
      { type: "kt-live2d-navigate", model: "custom", quality: "high" },
      "http://localhost",
    )
  } finally {
    delete models.custom
    vi.unstubAllGlobals()
    host.window.close()
  }
})
