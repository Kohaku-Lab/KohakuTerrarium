// @vitest-environment node
import { readFileSync } from "node:fs"
import { describe, expect, it } from "vitest"

import settingsRowSource from "@/design/settings/SettingsRow.vue?raw"

const styleSource = readFileSync("src/style.css", "utf8")

describe("reading-size CSS contracts", () => {
  it("keeps the touch input floor while allowing larger reading text", () => {
    const coarsePointerRule = styleSource.match(
      /@media \(pointer: coarse\) \{[\s\S]*?\[contenteditable="true"\] \{[\s\S]*?\n  \}\n\}/,
    )?.[0]

    expect(coarsePointerRule).toContain("font-size: max(16px, 1rem) !important;")
    expect(coarsePointerRule).not.toContain("font-size: 16px !important;")
  })

  it("scales a setting's title and hint with the root reading size", () => {
    expect(settingsRowSource).toContain("kt-text-body")
    expect(settingsRowSource).toContain("kt-text-caption")
    expect(settingsRowSource).not.toMatch(/text-\[\d+px\]/)
  })

  it("follows the size of text set in the browser, with the smaller scale at 14px of 16", () => {
    expect(styleSource).toContain("font-size: var(--kt-reading-root-size, 100%);")
    expect(styleSource).toMatch(
      /html\[data-reading-size="smaller"\] \{\s*--kt-reading-root-size: 87\.5%;/,
    )
    expect(styleSource).toMatch(
      /html:not\(\[data-reading-size="smaller"\]\):not\(\[data-reading-size="larger"\]\) \{\s*--kt-reading-root-size: 100%;/,
    )
  })
})
