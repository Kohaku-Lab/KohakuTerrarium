/** Mermaid's colours from the gems: quiet boxes, stone lines, and charts in the four series colours. */

import { GEM_TOKENS, SERIES_TOKENS } from "./gemTokens.js"

const channels = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16))

/** `share` of `color` over `ground`, as one opaque colour. */
function mix(color, ground, share) {
  const under = channels(ground)
  const out = channels(color).map((c, i) => Math.round(c * share + under[i] * (1 - share)))
  return `#${out.map((c) => c.toString(16).padStart(2, "0")).join("")}`
}

/** `themeVariables` for Mermaid's `base` theme on a light or dark page. */
export function mermaidTheme(dark) {
  const gem = GEM_TOKENS[dark ? "dark" : "light"]
  const series = SERIES_TOKENS.map((name) => gem[name])
  const wash = (name) => mix(gem[`mark-${name}`], gem.card, dark ? 0.24 : 0.12)
  const greys = [gem["mark-off"], gem["line-strong"]]
  const pie = Array.from({ length: 12 }, (_, i) => [`pie${i + 1}`, series[i] ?? greys[i % 2]])
  const axis = (name) => ({
    [`${name}AxisLabelColor`]: gem.muted,
    [`${name}AxisTitleColor`]: gem["text-2"],
    [`${name}AxisTickColor`]: gem["line-strong"],
    [`${name}AxisLineColor`]: gem["line-strong"],
  })
  return {
    darkMode: dark,
    fontFamily: "inherit",
    useGradient: false,
    dropShadow: "none",
    background: gem.card,
    primaryColor: wash("iolite"),
    primaryBorderColor: gem["mark-iolite"],
    primaryTextColor: gem.text,
    secondaryColor: wash("aquamarine"),
    secondaryBorderColor: gem["mark-aquamarine"],
    secondaryTextColor: gem.text,
    tertiaryColor: wash("amber"),
    tertiaryBorderColor: gem["mark-amber"],
    tertiaryTextColor: gem.text,
    textColor: gem.text,
    titleColor: gem.text,
    lineColor: gem.muted,
    clusterBkg: gem.code,
    clusterBorder: gem["line-strong"],
    edgeLabelBackground: gem.card,
    noteBkgColor: wash("amber"),
    noteBorderColor: gem["mark-amber"],
    noteTextColor: gem.text,
    ...Object.fromEntries(pie),
    // Names on the slices are dark in both modes; light pages thin the colours under them.
    pieSectionTextColor: GEM_TOKENS.light.text,
    pieOpacity: dark ? "1" : "0.7",
    pieStrokeColor: gem.card,
    pieStrokeWidth: "2px",
    pieOuterStrokeWidth: "0px",
    pieTitleTextColor: gem.text,
    pieTitleTextSize: "16px",
    pieLegendTextColor: gem["text-2"],
    pieLegendTextSize: "13px",
    xyChart: {
      backgroundColor: "transparent",
      titleColor: gem.text,
      ...axis("x"),
      ...axis("y"),
      plotColorPalette: [...series, gem["mark-off"]].join(","),
    },
  }
}
