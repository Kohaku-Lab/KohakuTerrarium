/**
 * Formulas in markdown and widgets. Their library is loaded when the first one is shown;
 * whoever read `mathParts` draws again when it is there.
 */

import { shallowRef } from "vue"

/** `{ mathPlugin, katex }`, or null until `loadMath` has brought them. */
export const mathParts = shallowRef(null)

const FORMULA = /\$[^$]+\$/
let loading = null

/** Whether `text` may hold a formula, once `\(` and `\[` are written as `$`. */
export const hasFormula = (text) => FORMULA.test(text)

export function loadMath() {
  loading ??= import("./mathParts.js").then(
    (parts) => (mathParts.value = parts),
    () => (loading = null),
  )
  return loading
}

/** Gives `md` formulas from the first text on that has one. */
export function applyMathRule(md) {
  let applied = false
  md.core.ruler.before("block", "kt_math", (state) => {
    if (applied || !hasFormula(state.src)) return
    if (!mathParts.value) return void loadMath()
    applied = true
    md.use(mathParts.value.mathPlugin)
  })
}
