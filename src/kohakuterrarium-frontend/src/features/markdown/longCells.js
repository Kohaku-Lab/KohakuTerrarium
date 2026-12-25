/**
 * Table cells with more than a few words keep a readable width, and those of a word, a
 * number or a date stay on one line; the table scrolls instead.
 */

const LONG = 16
const SHORT = 12
const WIDE = /[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uff00-\uff60]/g

/** Mark such cells with `md-cell-long` and `md-cell-short`. */
export function applyLongCellRule(md) {
  for (const name of ["th_open", "td_open"])
    md.renderer.rules[name] = (tokens, idx, options, env, self) => {
      const text = tokens[idx + 1]?.content || ""
      const width = text.length + (text.match(WIDE)?.length || 0)
      if (width > LONG) tokens[idx].attrJoin("class", "md-cell-long")
      else if (width && width <= SHORT) tokens[idx].attrJoin("class", "md-cell-short")
      return self.renderToken(tokens, idx, options)
    }
}
