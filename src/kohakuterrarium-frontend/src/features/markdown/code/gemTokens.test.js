// @vitest-environment node
import { describe, expect, it } from "vitest"

import { GEM_TOKENS } from "./gemTokens.js"

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const c = parseInt(hex.slice(at, at + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
function contrast(a, b) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

describe("gem tokens", () => {
  it.each(["light", "dark"])("keeps every ink readable on cards and code: %s", (mode) => {
    const gem = GEM_TOKENS[mode]
    const inks = Object.keys(gem).filter((name) => /^(ink-|text|muted|faint)/.test(name))
    expect(inks.length).toBeGreaterThan(8)
    for (const ground of [gem.card, gem.code])
      for (const name of inks) expect(contrast(gem[name], ground), name).toBeGreaterThanOrEqual(4.5)
  })
})
