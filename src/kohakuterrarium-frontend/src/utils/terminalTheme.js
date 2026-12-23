import { GEM_TOKENS } from "@/public/chat/gemTokens.js"

const COLORS = {
  background: "code",
  foreground: "text",
  cursor: "text",
  cursorAccent: "code",
  selectionBackground: "line-strong",
  red: "ink-coral",
  green: "ink-sage",
  yellow: "ink-amber",
  blue: "ink-sapphire",
  magenta: "ink-iolite",
  cyan: "ink-aquamarine",
  brightRed: "ink-coral",
  brightGreen: "ink-sage",
  brightYellow: "ink-amber",
  brightBlue: "ink-sapphire",
  brightMagenta: "ink-taaffeite",
  brightCyan: "ink-aquamarine",
}
// Black and white of a terminal are its page and its text, so they trade places in light.
const GREYS = {
  light: { black: "text", brightBlack: "muted", white: "muted", brightWhite: "faint" },
  dark: { black: "line", brightBlack: "faint", white: "text-2", brightWhite: "text" },
}

/** The xterm theme for a light or dark page: warm stone, with the gems as its 16 colours. */
export function terminalTheme(dark) {
  const mode = dark ? "dark" : "light"
  return Object.fromEntries(
    Object.entries({ ...COLORS, ...GREYS[mode] }).map(([name, token]) => [
      name,
      GEM_TOKENS[mode][token],
    ]),
  )
}
