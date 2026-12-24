/** The icons the first screen does not draw, which a built page has in a stylesheet of their own. */

const WANTED = "link[data-later]"

let coming = null

/** Put the sheet `wanted` names in its place; a page without it is drawn all the same. */
function take(wanted) {
  const sheet = document.createElement("link")
  sheet.rel = "stylesheet"
  sheet.crossOrigin = wanted.crossOrigin
  sheet.href = wanted.href
  return new Promise((resolve) => {
    sheet.onload = resolve
    sheet.onerror = () => {
      sheet.replaceWith(wanted)
      coming = null
      resolve()
    }
    wanted.replaceWith(sheet)
  })
}

/** Load them once, before the first view that may show them; tried again when that failed. */
export function loadLaterIcons() {
  const wanted = document.querySelector(WANTED)
  if (wanted) coming = take(wanted)
  return coming ?? Promise.resolve()
}
