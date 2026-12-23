import { describe, expect, it } from "vitest"

import { GEM_TOKENS } from "@/public/chat/gemTokens.js"

import { terminalTheme } from "./terminalTheme.js"

describe("terminalTheme", () => {
  it.each([true, false])(
    "draws on the code surface with 16 colours of the gems, dark: %s",
    (dark) => {
      const gem = GEM_TOKENS[dark ? "dark" : "light"]
      const theme = terminalTheme(dark)
      expect(theme.background).toBe(gem.code)
      expect(theme.foreground).toBe(gem.text)
      expect(theme.green).toBe(gem["ink-sage"])
      expect(Object.values(theme).every((color) => Object.values(gem).includes(color))).toBe(true)
      expect(Object.keys(theme)).toHaveLength(21)
    },
  )
})
