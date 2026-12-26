/**
 * PostCSS plugin that measures the screen in the page's own pixels.
 *
 * The user makes the whole page larger with `zoom` on `<html>`. A browser then still
 * takes `vh`, `vw`, the safe areas and the widths of `@media` from the screen as it is,
 * and enlarges what comes of them. Every style is written as if there were no zoom;
 * here `60vh` becomes `calc(60 * var(--kt-vh))`, a safe area is divided by the zoom, and
 * `@media (max-width: …)` asks the container `kt-screen`, which is `<html>`
 * (`src/style.css`, `src/platform/device/pageZoom.js`).
 */

const OWN = /^--kt-v[hw]$/
const UNIT = /(?<![\w.#]|\w-)([-+]?\d*\.?\d+)[dsl]?(v[hw])(?![\w.-])/g
const INSET = /env\(\s*safe-area-inset-\w+\s*(?:,[^()]*)?\)/g
const SIZE = /^\(\s*(?:(?:min|max)-)?(?:width|height)\b.*\)$/
const ANY_SIZE = /\((?:[^()]*[\s<>=])?(?:(?:min|max)-)?(?:width|height)\b/
const OF_PAGE = /^(?:html|:root)[^\s>+~]*$/

/** `value` of a declaration with the screen in the page's own pixels. */
export const ownUnits = (value) =>
  value
    .replace(UNIT, (_, count, unit) => `calc(${count} * var(--kt-${unit}))`)
    .replace(INSET, (inset) => `calc(${inset} / var(--kt-zoom, 1))`)

/** The media query `params` as `[{media, screen}]`, one of which has to hold; null when it asks no size. */
export function ownQueries(params) {
  if (!ANY_SIZE.test(params)) return null
  return params.split(",").map((way) => {
    const parts = way.trim().split(/\s+and\s+/)
    const sizes = parts.filter((part) => SIZE.test(part))
    const others = parts.filter((part) => !SIZE.test(part))
    if (others.some((part) => ANY_SIZE.test(part)))
      throw new Error(`The size in "@media ${params}" stands in a part this build cannot read`)
    return { media: others.join(" and "), screen: sizes.join(" and ") }
  })
}

export function pageScreen() {
  return {
    postcssPlugin: "kt-page-screen",
    Declaration(node) {
      if (OWN.test(node.prop) || node.value.includes("var(--kt-zoom")) return
      const value = ownUnits(node.value)
      if (value !== node.value) node.value = value
    },
    AtRule: {
      media(rule, { AtRule }) {
        const ways = ownQueries(rule.params)
        if (!ways) return
        rule.walkRules((one) => {
          if (one.selectors.some((selector) => OF_PAGE.test(selector)))
            throw one.error("The page itself cannot ask for its own size: style what is in it")
        })
        for (const { media, screen } of ways) {
          let made = null
          if (screen) made = new AtRule({ name: "container", params: `kt-screen ${screen}` })
          const inner = made || new AtRule({ name: "media", params: media })
          inner.append(rule.nodes.map((node) => node.clone()))
          if (made && media) made = new AtRule({ name: "media", params: media, nodes: [inner] })
          rule.before(made || inner)
        }
        rule.remove()
      },
    },
  }
}
pageScreen.postcss = true
