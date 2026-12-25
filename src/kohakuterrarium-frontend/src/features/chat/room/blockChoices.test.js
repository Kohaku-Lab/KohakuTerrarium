import { beforeEach, expect, it, vi } from "vitest"

const load = async () => {
  vi.resetModules()
  return (await import("./blockChoices")).blockChoices
}

beforeEach(() => localStorage.clear())

it("keeps what was chosen in each block over a reload", async () => {
  const before = await load()
  before.setInlineUiState("m1", 0, 0, 0, { values: { a: 1 } })
  before.setInlineUiState("m1", 0, 0, 0, { sent: true })
  before.setInlineUiState("m1", 0, 0, 1, { values: { b: 2 } })
  const after = await load()
  expect(after.inlineUiStateOf("m1", 0, 0, 0)).toEqual({ values: { a: 1 }, sent: true })
  expect(after.inlineUiStateOf("m1", 0, 0, 1)).toEqual({ values: { b: 2 } })
  expect(after.inlineUiStateOf("m2", 0, 0, 0)).toBe(null)
})

it("keeps the 200 messages changed last", async () => {
  const choices = await load()
  for (let i = 0; i < 200; i++) choices.setInlineUiState(`m${i}`, 0, 0, 0, { i })
  choices.setInlineUiState("m0", 0, 0, 0, { again: true })
  choices.setInlineUiState("new", 0, 0, 0, {})
  expect(choices.inlineUiStateOf("m0", 0, 0, 0)).toEqual({ i: 0, again: true })
  expect(choices.inlineUiStateOf("m1", 0, 0, 0)).toBe(null)
})
