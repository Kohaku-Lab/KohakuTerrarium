/**
 * Signs that nobody sees, such as one that turns the rest of a line around, made visible.
 *
 * KT has the same in `utils/wording/signs.py`; the cases of both are in
 * `tests/fixtures/hidden_signs.json`.
 */

// Control and format characters; the joiners inside emoji and many scripts stay.
const HIDDEN = /(?![\n\t\u200c\u200d])[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/gu

const mark = (sign) => `[U+${sign.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")}]`

/** `text`, such as a path or a command, for the eye alone: each hidden sign as `[U+202E]`. */
export const signsShown = (text) =>
  String(text ?? "")
    .replace(/\r\n/g, "\n")
    .replace(HIDDEN, mark)
