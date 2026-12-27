/**
 * Vite plugin that keeps of a Noto Sans font with Chinese signs only the parts with the signs in use.
 *
 * Its package has Latin letters too, which the page draws in Inter, and one part of 2.5 MB
 * with thousands of rare signs, all of which a page would load for a single one.
 */

const SHEET = /@fontsource-variable\/noto-sans-tc\/wght\.css/
const FACE = /@font-face\s*\{[^}]*\}/g
const IN_USE = /-chinese-traditional-/

/** The `@font-face` rules of `css` for the signs in use. */
export function facesInUse(css) {
  const faces = (css.match(FACE) || []).filter((face) => IN_USE.test(face))
  if (!faces.length) throw new Error("the font for Chinese has no part with the signs in use")
  return faces.join("\n")
}

export function chineseFont() {
  return {
    name: "kt-chinese-font",
    enforce: "pre",
    transform: {
      filter: { id: SHEET },
      handler: (css) => (css.includes("@font-face") ? { code: facesInUse(css), map: null } : null),
    },
  }
}
