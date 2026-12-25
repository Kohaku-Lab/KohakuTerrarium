import { TokenTheme } from "monaco-editor/esm/vs/editor/common/languages/supports/tokenization.js"
import { StandaloneThemeService } from "monaco-editor/esm/vs/editor/standalone/browser/standaloneThemeService.js"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { GEM_TOKENS } from "@/features/markdown/code/gemTokens"

const defineTheme = vi.hoisted(() => vi.fn())
vi.mock("monaco-editor", () => ({ editor: { defineTheme }, languages: {} }))

import { gemMonacoData, gemMonacoTheme, loadMonaco } from "./gemMonaco"

beforeEach(() => {
  setActivePinia(createPinia())
  defineTheme.mockReset()
})
afterEach(() => vi.unstubAllGlobals())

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
    for (const { token, foreground } of rules.filter((rule) => rule.foreground))
      expect(foreground, token).toMatch(/^[0-9A-F]{6}$/)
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

it.each([true, false])(
  "gives every word of a language a gem colour in Monaco (dark: %s)",
  (dark) => {
    const gem = GEM_TOKENS[dark ? "dark" : "light"]
    vi.stubGlobal("CSS", { escape: (word) => word })
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {} }))
    const service = new StandaloneThemeService()
    service.defineTheme(gemMonacoTheme(dark), gemMonacoData(dark))
    service.setTheme(gemMonacoTheme(dark))
    const { tokenTheme } = service.getColorTheme()
    expect(tokenTheme).toBeInstanceOf(TokenTheme)
    const colorOf = (token) => {
      const id = (tokenTheme.match(1, token) >>> 15) & 0x1ff
      return tokenTheme.getColorMap()[id].toString()
    }
    const expected = {
      "string.key.json": "ink-sapphire",
      "string.value.json": "ink-sage",
      "keyword.json": "ink-amber",
      "number.json": "ink-amber",
      "delimiter.bracket.json": "text",
      "string.yaml": "ink-sage",
      "type.yaml": "ink-sapphire",
      "attribute.value.html": "ink-sage",
      "number.hex": "ink-amber",
      "string.sql": "ink-sage",
      "keyword.flow": "mark-iolite",
      invalid: "ink-coral",
    }
    for (const [token, name] of Object.entries(expected))
      expect(colorOf(token), token).toBe(gem[name].toLowerCase())
  },
)
