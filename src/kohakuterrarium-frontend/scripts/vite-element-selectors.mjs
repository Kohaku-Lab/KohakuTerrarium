/**
 * The styles of Element Plus without selectors that make every change of a class dear.
 *
 * `[class*=small] [class*=decrease]` makes the browser judge every element of the
 * page anew whenever any class above it changes. The classes meant by it do not.
 */

const SIZED =
  /\.el-input-number\.is-controls-right\[class\*="?(large|small)"?\] \[class\*="?(increase|decrease)"?\]/g

/** `css` with the classes of the number field named in place of parts of them. */
export function withNamedClasses(css) {
  return css.replace(
    SIZED,
    ".el-input-number.el-input-number--$1.is-controls-right .el-input-number__$2",
  )
}

/** Vite plugin that does it to the style files of the library. */
export function elementSelectors() {
  return {
    name: "kt-element-selectors",
    enforce: "pre",
    transform(code, id) {
      if (!/[\\/]element-plus[\\/].*\.css(\?|$)/.test(id)) return null
      const out = withNamedClasses(code)
      return out === code ? null : { code: out, map: null }
    },
  }
}
