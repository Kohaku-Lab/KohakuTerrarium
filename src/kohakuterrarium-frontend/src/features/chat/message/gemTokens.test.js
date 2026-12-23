import { createGenerator } from "@unocss/core"
import { presetWind } from "unocss"
import { describe, expect, it } from "vitest"

import unoConfig from "../../../../uno.config.js"
import { GEM_TOKENS, SERIES_TOKENS, gemTokensCss } from "./gemTokens.js"
import { mermaidTheme } from "./mermaidTheme.js"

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
  it("has the agreed iolite of the dark mode and warm stone under code", () => {
    expect(GEM_TOKENS.dark["ink-iolite"]).toBe("#ddd0f0")
    expect(GEM_TOKENS.dark["mark-iolite"]).toBe("#9d94f0")
    expect(GEM_TOKENS.dark.code).toBe("#1a1816")
    expect(GEM_TOKENS.light.code).toBe("#f1ede7")
  })

  it.each(["light", "dark"])("keeps every ink readable on cards and code: %s", (mode) => {
    const gem = GEM_TOKENS[mode]
    const inks = Object.keys(gem).filter((name) => /^(ink-|text|muted|faint)/.test(name))
    expect(inks.length).toBeGreaterThan(8)
    for (const ground of [gem.card, gem.code])
      for (const name of inks) expect(contrast(gem[name], ground), name).toBeGreaterThanOrEqual(4.5)
  })

  it("puts both modes on the page", () => {
    const [light, dark] = gemTokensCss().split("\n")
    expect(light).toMatch(/^:root\{.*--kg-mark-iolite:#5a4fcf/)
    expect(dark).toMatch(/^html\.dark\{.*--kg-mark-iolite:#9d94f0/)
    expect(Object.keys(GEM_TOKENS.dark)).toEqual(Object.keys(GEM_TOKENS.light))
  })

  it("lets iolite utilities follow the mode, and filled buttons keep their solid", async () => {
    const uno = await createGenerator({ rules: unoConfig.rules, theme: unoConfig.theme })
    const { css } = await uno.generate(
      "text-iolite border-iolite/40 ring-iolite bg-iolite-mark text-sage-ink",
      {
        preflights: false,
      },
    )
    expect(css).toContain("color:var(--kg-ink-iolite)")
    expect(css).toContain("color-mix(in srgb, var(--kg-mark-iolite) 40%, transparent)")
    expect(css).toContain("--un-ring-color:var(--kg-mark-iolite)")
    expect(css).toContain("background-color:var(--kg-mark-iolite)")
    expect(css).toContain("color:var(--kg-ink-sage)")
    expect(unoConfig.theme.colors.iolite.DEFAULT.toLowerCase()).toBe("#5a4fcf")
  })

  it("writes words in the ink of their gem on a light page, in the gem on a dark one and on icons", async () => {
    const uno = await createGenerator({
      rules: unoConfig.rules,
      theme: unoConfig.theme,
      preflights: unoConfig.preflights,
      presets: [presetWind()],
    })
    const { css } = await uno.generate("text-amber text-amber-shadow text-coral/60 bg-amber")
    const words = (selector) =>
      css
        .split("\n")
        .find((line) => line.startsWith(selector) && line.includes("--kt-word-"))
        .replace(/\s/g, "")
    expect(words(":root")).toContain("--kt-word-amber:var(--kg-ink-amber);")
    expect(words(":root")).toContain("--kt-word-amber-shadow:var(--kg-ink-amber);")
    expect(words('html.dark, [class*="i-carbon-"]')).toContain(
      "--kt-word-amber:var(--kt-color-amber);--kt-word-amber-shadow:var(--kt-color-amber-shadow);",
    )
    expect(css).toContain(".text-amber{color:var(--kt-word-amber);}")
    expect(css).toContain(".text-amber-shadow{color:var(--kt-word-amber-shadow);}")
    expect(css).toContain("color-mix(in srgb, var(--kt-word-coral) 60%, transparent)")
    expect(css).toMatch(/\.bg-amber\{[^}]*rgb\(212 146 10/)
  })

  it.each([false, true])("draws Mermaid charts in the four series colours, dark: %s", (dark) => {
    const gem = GEM_TOKENS[dark ? "dark" : "light"]
    const theme = mermaidTheme(dark)
    const series = SERIES_TOKENS.map((name) => gem[name])
    expect([theme.pie1, theme.pie2, theme.pie3, theme.pie4]).toEqual(series)
    expect(theme.xyChart.plotColorPalette.split(",").slice(0, 4)).toEqual(series)
    expect(contrast(theme.primaryTextColor, theme.primaryColor)).toBeGreaterThan(4.5)
  })
})
