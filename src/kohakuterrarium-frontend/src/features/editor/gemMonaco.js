/** Monaco with the Kohaku gems colours: the same words and stone ground as code in the chat. */

import { importMonaco } from "@/features/editor/importMonaco"
import { GEM_TOKENS } from "@/features/markdown/code/gemTokens"

/** The Monaco theme of a dark or light page. */
export const gemMonacoTheme = (dark) => (dark ? "kohaku-dark" : "kohaku-light")

/** `#rrggbb` or `rgba(r, g, b, a)` as the `#rrggbbaa` that Monaco reads. */
function hex(color) {
  if (color.startsWith("#")) return color
  const [r, g, b, a] = color.match(/[\d.]+/g).map(Number)
  return `#${[r, g, b, Math.round(a * 255)].map((c) => c.toString(16).padStart(2, "0")).join("")}`
}

/** The theme data of `defineTheme` for a dark or light page. */
export function gemMonacoData(dark) {
  const gem = GEM_TOKENS[dark ? "dark" : "light"]
  const words = (name, tokens) =>
    tokens.map((token) => ({ token, foreground: gem[name].slice(1).toUpperCase() }))
  const colors = {
    "editor.background": gem.code,
    "editor.foreground": gem.text,
    "editorGutter.background": gem.code,
    "editorLineNumber.foreground": gem.faint,
    "editorLineNumber.activeForeground": gem.text,
    "editorCursor.foreground": gem["mark-iolite"],
    "editor.selectionBackground": gem["edge-iolite"],
    "editor.inactiveSelectionBackground": gem["wash-iolite"],
    "editor.selectionHighlightBackground": gem["wash-iolite"],
    "editor.wordHighlightBackground": gem["wash-iolite"],
    "editor.wordHighlightStrongBackground": gem["wash-iolite"],
    "editor.lineHighlightBorder": gem.line,
    "editor.findMatchBackground": gem["edge-iolite"],
    "editor.findMatchHighlightBackground": gem["wash-amber"],
    "editorBracketMatch.background": gem["wash-iolite"],
    "editorBracketMatch.border": gem["mark-iolite"],
    "editorBracketHighlight.foreground1": gem["text-2"],
    "editorBracketHighlight.foreground2": gem["ink-taaffeite"],
    "editorBracketHighlight.foreground3": gem["ink-aquamarine"],
    "editorBracketHighlight.unexpectedBracket.foreground": gem["ink-coral"],
    "editorIndentGuide.background1": gem.line,
    "editorIndentGuide.activeBackground1": gem["line-strong"],
    "editorWhitespace.foreground": gem["line-strong"],
    "editorWidget.background": gem.card,
    "editorWidget.foreground": gem.text,
    "editorWidget.border": gem["line-strong"],
    "editorSuggestWidget.selectedBackground": gem["wash-iolite"],
    "editorSuggestWidget.selectedForeground": gem["ink-iolite"],
    "editorSuggestWidget.selectedIconForeground": gem["ink-iolite"],
    "editorSuggestWidget.highlightForeground": gem["ink-iolite"],
    "editorSuggestWidget.focusHighlightForeground": gem["ink-iolite"],
    "input.background": gem.code,
    "input.foreground": gem.text,
    "input.border": gem["line-strong"],
    "input.placeholderForeground": gem.faint,
    "menu.background": gem.card,
    "menu.foreground": gem.text,
    "menu.border": gem["line-strong"],
    "menu.selectionBackground": gem["wash-iolite"],
    "menu.selectionForeground": gem["ink-iolite"],
    "menu.separatorBackground": gem.line,
    "list.hoverBackground": gem["wash-iolite"],
    "list.focusBackground": gem["wash-iolite"],
    "list.focusForeground": gem["ink-iolite"],
    "list.highlightForeground": gem["ink-iolite"],
    "diffEditor.insertedTextBackground": gem["wash-sage"],
    "diffEditor.insertedLineBackground": gem["wash-sage"],
    "diffEditor.removedTextBackground": gem["wash-removed"],
    "diffEditor.removedLineBackground": gem["wash-removed"],
    "diffEditor.diagonalFill": gem.line,
    "diffEditor.unchangedRegionBackground": gem.card,
    "diffEditor.unchangedRegionForeground": gem.muted,
    "diffEditor.unchangedRegionShadow": gem.line,
    "scrollbar.shadow": gem.line,
    focusBorder: gem["mark-iolite"],
  }
  return {
    base: dark ? "vs-dark" : "vs",
    inherit: false,
    rules: [
      ...words("text", ["", "identifier", "delimiter", "variable"]),
      ...words("muted", ["comment", "delimiter.html", "delimiter.xml", "metatag"]),
      ...words("mark-iolite", ["keyword", "tag", "type"]),
      ...words("ink-sage", ["string", "attribute.value", "regexp"]),
      ...words("ink-amber", ["number", "constant", "string.escape", "attribute.value.number"]),
      ...words("ink-amber", ["keyword.json"]),
      ...words("ink-sapphire", ["attribute.name", "annotation", "key", "string.key", "type.yaml"]),
      ...words("ink-sapphire", ["predefined", "variable.predefined"]),
      ...words("ink-coral", ["invalid"]),
      { token: "emphasis", fontStyle: "italic" },
      { token: "strong", fontStyle: "bold" },
    ],
    colors: Object.fromEntries(Object.entries(colors).map(([key, color]) => [key, hex(color)])),
  }
}

let loading = null

async function load() {
  const monaco = await importMonaco()
  for (const dark of [false, true]) {
    monaco.editor.defineTheme(gemMonacoTheme(dark), gemMonacoData(dark))
  }
  return monaco
}

/** Monaco, loaded on first use with both themes defined; after a failure the next call tries again. */
export function loadMonaco() {
  loading ??= load().catch((error) => {
    loading = null
    throw error
  })
  return loading
}
