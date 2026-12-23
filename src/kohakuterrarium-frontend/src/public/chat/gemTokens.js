/**
 * The Kohaku gems colours that change with light and dark, by their token name.
 *
 * `ink-` is text, `mark-` is a dot, line, bar or focus ring, `wash-` is a tinted
 * background with its `edge-`, `solid-` is a filled button under white text.
 * `uno.config.js` puts them on the page as `--kg-<name>`; code that draws without
 * CSS (terminals, Mermaid) reads them here.
 */

const LIGHT = {
  code: "#f1ede7",
  card: "#ffffff",
  line: "#e5dfd7",
  "line-strong": "#cdc5ba",
  text: "#24211d",
  "text-2": "#4a4540",
  muted: "#655e57",
  faint: "#6d665f",
  "ink-iolite": "#5a4fcf",
  "ink-aquamarine": "#1b6b5a",
  "ink-amber": "#7c5300",
  "ink-coral": "#a94646",
  "ink-sapphire": "#0f52ba",
  "ink-taaffeite": "#6b4670",
  "ink-sage": "#3a6b48",
  "mark-iolite": "#5a4fcf",
  "mark-aquamarine": "#4c9989",
  "mark-amber": "#d4920a",
  "mark-coral": "#d46b6b",
  "mark-sapphire": "#0f52ba",
  "mark-taaffeite": "#a57eae",
  "mark-sage": "#5a9e6f",
  "mark-off": "#a09a92",
  "wash-iolite": "rgba(90, 79, 207, 0.1)",
  "wash-amber": "rgba(212, 146, 10, 0.1)",
  "wash-sage": "rgba(90, 158, 111, 0.16)",
  "wash-removed": "rgba(212, 107, 107, 0.15)",
  "edge-iolite": "rgba(90, 79, 207, 0.4)",
  "solid-iolite": "#5a4fcf",
  "solid-iolite-hover": "#312a7a",
  "solid-amber": "#966200",
  "solid-coral": "#a94646",
}

const DARK = {
  code: "#1a1816",
  card: "#2a2724",
  line: "#3a3632",
  "line-strong": "#4a4540",
  text: "#f3efe9",
  "text-2": "#d6d0c8",
  muted: "#a8a29a",
  faint: "#a39d95",
  "ink-iolite": "#ddd0f0",
  "ink-aquamarine": "#a9d8cd",
  "ink-amber": "#f0cf8c",
  "ink-coral": "#eba9a9",
  "ink-sapphire": "#b5cdf5",
  "ink-taaffeite": "#e8d5ed",
  "ink-sage": "#a8d5b5",
  "mark-iolite": "#9d94f0",
  "mark-aquamarine": "#4c9989",
  "mark-amber": "#d4920a",
  "mark-coral": "#d46b6b",
  "mark-sapphire": "#6f9be6",
  "mark-taaffeite": "#a57eae",
  "mark-sage": "#5a9e6f",
  "mark-off": "#a09a92",
  "wash-iolite": "rgba(90, 79, 207, 0.24)",
  "wash-amber": "rgba(212, 146, 10, 0.1)",
  "wash-sage": "rgba(90, 158, 111, 0.2)",
  "wash-removed": "rgba(212, 107, 107, 0.2)",
  "edge-iolite": "rgba(157, 148, 240, 0.5)",
  "solid-iolite": "#5a4fcf",
  "solid-iolite-hover": "#312a7a",
  "solid-amber": "#966200",
  "solid-coral": "#a94646",
}

/** Token name -> colour, for `"light"` and `"dark"`. */
export const GEM_TOKENS = { light: LIGHT, dark: DARK }

/** The gems as words on a dark terminal: stronger than ink, which is its bright row. */
export const TERMINAL_DARK = {
  coral: "#e48a8a",
  sage: "#7cc493",
  amber: "#e6a92a",
  sapphire: "#6f9be6",
  iolite: "#9d94f0",
  aquamarine: "#73c2b1",
}

/** Colours of the first four series of a chart, in their order. */
export const SERIES_TOKENS = ["mark-iolite", "mark-aquamarine", "mark-amber", "mark-taaffeite"]

/** The style sheet that defines `--kg-<name>` for light and, where it differs, dark. */
export function gemTokensCss() {
  const block = (selector, entries) =>
    `${selector}{${entries.map(([name, value]) => `--kg-${name}:${value}`).join(";")}}`
  const changed = Object.entries(DARK).filter(([name, value]) => LIGHT[name] !== value)
  return `${block(":root", Object.entries(LIGHT))}\n${block("html.dark", changed)}`
}
