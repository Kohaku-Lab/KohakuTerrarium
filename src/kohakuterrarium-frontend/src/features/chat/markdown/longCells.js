/** Table cells with more than a few words keep a readable width; the table scrolls instead. */

const LONG = 16
const WIDE = /[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uff00-\uff60]/g

/** Mark such cells with `md-cell-long`. */
export function applyLongCellRule(md) {
  for (const name of ["th_open", "td_open"])
    md.renderer.rules[name] = (tokens, idx, options, env, self) => {
      const text = tokens[idx + 1]?.content || ""
      if (text.length + (text.match(WIDE)?.length || 0) > LONG)
        tokens[idx].attrJoin("class", "md-cell-long")
      return self.renderToken(tokens, idx, options)
    }
}
