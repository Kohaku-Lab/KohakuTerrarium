/**
 * Kohaku Gems, the look of KT, for a page that asks for it by its name:
 * `<link rel="stylesheet" href="kohaku-gems">`. The style sheet stands in the place of that
 * tag, so the page needs no network and its own styles, which follow, win. Light and dark
 * follow the `color-scheme` of the frame.
 */

// Text in which a tag is no tag is matched first, and stays.
const PARTS =
  /<!--[\s\S]*?-->|<(script|style|textarea|title)\b[\s\S]*?<\/\1\s*>|<link\b[^>]*?\bhref\s*=\s*(["']?)kohaku-gems(?:\.css)?\2(?=[\s/>])[^>]*>/gi

let sheet = ""

const isLink = (part) => /^<link/i.test(part)

/** Whether the page asks for the style sheet. */
export function wantsGems(html) {
  return (String(html ?? "").match(PARTS) || []).some(isLink)
}

/** Loads the style sheet when the page asks for it; `withGems` needs it. */
export async function gemsReady(html) {
  if (sheet || !wantsGems(html)) return
  const { default: css } = await import("./kohaku-gems.css?raw")
  // One line, so that the lines of the page keep their numbers.
  sheet = css.replace(/\s*\n\s*/g, " ")
}

/** The page with the style sheet in the place of its first link to it; another link goes, and with `isIn` each. */
export function withGems(html, isIn = false) {
  if (!sheet) return html
  return html.replace(PARTS, (part) => {
    if (!isLink(part)) return part
    const style = isIn ? "" : `<style>${sheet}</style>`
    isIn = true
    return style
  })
}
