import { beforeEach, expect, it, vi } from "vitest"

import { GEM_TOKENS } from "@/features/chat/message/gemTokens"

const defineTheme = vi.hoisted(() => vi.fn())
vi.mock("monaco-editor", () => ({ editor: { defineTheme }, languages: {} }))

import { gemMonacoData, gemMonacoTheme, loadMonaco } from "./gemMonaco"

beforeEach(() => defineTheme.mockReset())

it.each([
  [true, "dark", "vs-dark"],
  [false, "light", "vs"],
])("takes the ground and the words from the gem tokens (dark: %s)", (dark, name, base) => {
  const gem = GEM_TOKENS[name]
  const theme = gemMonacoData(dark)
  expect(theme.base).toBe(base)
  expect(theme.colors["editor.background"]).toBe(gem.code)
  expect(theme.colors["editor.foreground"]).toBe(gem.text)
  const string = theme.rules.find((rule) => rule.token === "string")
  expect(`#${string.foreground}`.toLowerCase()).toBe(gem["ink-sage"].toLowerCase())
})

it("writes every colour as the hex digits that Monaco reads", () => {
  for (const dark of [true, false]) {
    const { colors, rules } = gemMonacoData(dark)
    for (const [key, color] of Object.entries(colors))
      expect(color, key).toMatch(/^#([0-9a-f]{6}|[0-9a-f]{8})$/i)
    for (const { token, foreground } of rules) expect(foreground, token).toMatch(/^[0-9A-F]{6}$/)
  }
})

it("defines both themes once, and tries again after a failure", async () => {
  defineTheme.mockImplementationOnce(() => {
    throw new Error("offline")
  })
  await expect(loadMonaco()).rejects.toThrow("offline")
  defineTheme.mockClear()
  const monaco = await loadMonaco()
  expect(await loadMonaco()).toBe(monaco)
  expect(defineTheme.mock.calls.map(([name]) => name)).toEqual([
    gemMonacoTheme(false),
    gemMonacoTheme(true),
  ])
})
