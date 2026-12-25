import { GEM_TOKENS, TERMINAL_DARK } from "@/features/markdown/code/gemTokens.js"

const PAGE = {
  background: "code",
  foreground: "text",
  cursor: "text",
  cursorAccent: "code",
  selectionBackground: "line-strong",
}
const HUES = {
  red: "coral",
  green: "sage",
  yellow: "amber",
  blue: "sapphire",
  magenta: "iolite",
  cyan: "aquamarine",
}
// Black and white of a terminal are its page and its text, so they trade places in light.
const GREYS = {
  light: { black: "text", brightBlack: "muted", white: "muted", brightWhite: "faint" },
  dark: { black: "line", brightBlack: "faint", white: "text-2", brightWhite: "text" },
}

/** The xterm theme for a light or dark page: warm stone, with the gems as its 16 colours. */
export function terminalTheme(dark) {
  const gem = GEM_TOKENS[dark ? "dark" : "light"]
  const theme = {}
  for (const [name, token] of Object.entries({ ...PAGE, ...GREYS[dark ? "dark" : "light"] }))
    theme[name] = gem[token]
  for (const [name, stone] of Object.entries(HUES)) {
    theme[name] = dark ? TERMINAL_DARK[stone] : gem[`ink-${stone}`]
    theme[`bright${name[0].toUpperCase()}${name.slice(1)}`] = gem[`ink-${stone}`]
  }
  theme.brightMagenta = gem["ink-taaffeite"]
  return theme
}
