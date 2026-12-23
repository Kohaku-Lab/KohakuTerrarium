import { describe, expect, it } from "vitest"

import { GEM_TOKENS, TERMINAL_DARK } from "@/features/chat/message/gemTokens.js"

import { terminalTheme } from "./terminalTheme.js"

describe("terminalTheme", () => {
  it.each([true, false])(
    "draws on the code surface with 16 colours of the gems, dark: %s",
    (dark) => {
      const gem = GEM_TOKENS[dark ? "dark" : "light"]
      const theme = terminalTheme(dark)
      const known = [...Object.values(gem), ...Object.values(TERMINAL_DARK)]
      expect(theme.background).toBe(gem.code)
      expect(theme.foreground).toBe(gem.text)
      expect(theme.green).toBe(dark ? TERMINAL_DARK.sage : gem["ink-sage"])
      expect(Object.values(theme).every((color) => known.includes(color))).toBe(true)
      expect(Object.keys(theme)).toHaveLength(21)
    },
  )

  it("tells the bright row from the plain one in the dark", () => {
    const theme = terminalTheme(true)
    for (const name of ["Red", "Green", "Yellow", "Blue", "Magenta", "Cyan"])
      expect(theme[`bright${name}`]).not.toBe(theme[name.toLowerCase()])
  })
})
