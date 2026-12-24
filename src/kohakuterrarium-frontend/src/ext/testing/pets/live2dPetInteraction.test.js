import { JSDOM } from "jsdom"
import { afterAll, expect, it } from "vitest"
import {
  readSelection,
  movedBeyondClick,
  STATE_KEY,
} from "../../../../../../examples/packages/live2d_pet/ui/interaction.js"

const document = new JSDOM("", { url: "http://localhost" })
const sessionStorage = document.window.sessionStorage
afterAll(() => document.window.close())

it("ignores malformed saved state and filters unknown expressions", () => {
  sessionStorage.setItem(STATE_KEY, "broken")
  expect(readSelection(sessionStorage)).toBeNull()
  sessionStorage.setItem(STATE_KEY, JSON.stringify({ version: 2, motion: "Sleep" }))
  expect(readSelection(sessionStorage)).toBeNull()
  sessionStorage.setItem(
    STATE_KEY,
    JSON.stringify({ version: 1, motion: "invalid", expressions: ["抬手", "抬手", "missing"] }),
  )
  expect(readSelection(sessionStorage)).toEqual({ motion: "Idle", expressions: ["抬手"] })
  sessionStorage.clear()
})

it("separates click jitter from a drag in either direction", () => {
  expect(movedBeyondClick({ x: 20, y: 20 }, { x: 22, y: 21 })).toBe(false)
  expect(movedBeyondClick({ x: 20, y: 20 }, { x: 13, y: 20 })).toBe(true)
  expect(movedBeyondClick({ x: 20, y: 20 }, { x: 25, y: 25 })).toBe(true)
})
