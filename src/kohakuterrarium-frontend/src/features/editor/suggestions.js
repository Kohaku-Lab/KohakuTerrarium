const PROSE = new Set(["markdown", "html", "plaintext"])

/**
 * Editor options for the list of words while typing: none by itself where the
 * text is mostly sentences. Ctrl+Space still opens it.
 */
export const suggestionOptions = (language) => ({ quickSuggestions: !PROSE.has(language) })
