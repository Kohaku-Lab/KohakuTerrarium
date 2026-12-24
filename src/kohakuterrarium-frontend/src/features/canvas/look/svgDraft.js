/** The address of an SVG that is still being written, drawn as far as it goes; "" without one. */
export function svgDraft(text) {
  const whole = text.slice(0, text.lastIndexOf(">") + 1)
  // The HTML parser closes what is open and runs nothing.
  const svg = new DOMParser().parseFromString(whole, "text/html").querySelector("svg")
  if (!svg) return ""
  const drawn = new XMLSerializer().serializeToString(svg)
  return `data:image/svg+xml,${encodeURIComponent(drawn)}`
}
