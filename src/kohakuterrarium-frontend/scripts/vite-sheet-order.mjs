/**
 * Vite plugin that puts a stylesheet loaded later where it stands in the cascade.
 *
 * Vite adds it at the end of the page, where it would win over the sheets that are
 * meant to override it. The sheets of Element Plus (`element-…`) go before the
 * app's own (`startup-…`), and the styles of views (`styles-…`) before the icons
 * (`icons-…`) and the utility classes (`utilities-…`). Every other sheet stays at the end.
 */

/** Put the stylesheet `link` into the page. */
export function placeSheet(link) {
  const name = (href) => href.split("/").at(-1)
  const next = { element: /^startup-/, styles: /^(icons|utilities)-/ }[
    name(link.href).split("-")[0]
  ]
  const sheets = [...document.querySelectorAll('link[rel="stylesheet"], link[data-later]')]
  const before = next && sheets.find(({ href }) => next.test(name(href)))
  if (before) before.before(link)
  else document.head.appendChild(link)
}

const APPEND = "document.head.appendChild(link)"

export function sheetOrder() {
  return {
    name: "kt-sheet-order",
    apply: "build",
    transform(code, id) {
      if (!id.includes("vite/preload-helper")) return null
      if (code.split(APPEND).length !== 2)
        this.error(`Vite's preload helper no longer contains ${APPEND}`)
      return { code: `${code.replace(APPEND, "placeSheet(link)")}\n${placeSheet}`, map: null }
    },
  }
}
