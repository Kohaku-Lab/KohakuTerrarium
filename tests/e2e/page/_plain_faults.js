// The plain faults a page shows right now, one line of text for each:
// words or signs that stand on each other, words smaller than 11 px, things
// out of the window, and a page that is wider than the window. What floats
// over the page covers what is below it and is no fault.
() => {
  const W = innerWidth
  const H = innerHeight
  const faults = new Set()
  const style = (e) => getComputedStyle(e)
  const name = (e) => `${e.tagName.toLowerCase()}.${(e.getAttribute("class") || "").split(/\s+/).slice(0, 6).join(".")}`

  const up = function* (e) {
    for (; e && e !== document.body; e = e.parentElement) yield e
  }
  // What a closed fold holds has its place in the page, but is not drawn.
  const hidden = (e) => !e.checkVisibility() || [...up(e)].some((x) => style(x).visibility === "hidden" || style(x).clipPath.startsWith("inset(50%") || +style(x).opacity < 0.05)
  const isSign = (e) => /(^|\s)i-carbon-/.test(e.getAttribute("class") || "")
  // A sign is drawn as a filled box and covers nothing but its own lines.
  const solid = (e) => {
    if (isSign(e) || style(e).backgroundClip === "text") return false
    const color = style(e).backgroundColor
    return !/^rgba|\//.test(color) || parseFloat(color.match(/([\d.]+)\)$/)[1]) > 0.85
  }

  // The part of `r` that no box around `e` cuts off.
  const shown = (e, r) => {
    let { left, top, right, bottom } = r
    for (const x of up(e)) {
      if (style(x).overflowX === "visible" && style(x).overflowY === "visible") continue
      const q = x.getBoundingClientRect()
      left = Math.max(left, q.left)
      top = Math.max(top, q.top)
      right = Math.min(right, q.right)
      bottom = Math.min(bottom, q.bottom)
    }
    return { left, top, right, bottom }
  }

  // Whether nothing solid lies over `e` at a point.
  const seen = (e, x, y) => {
    for (const over of document.elementsFromPoint(x, y)) {
      if (over === e || over.contains(e) || e.contains(over)) return true
      if (solid(over)) return false
    }
    return false
  }

  const marks = []
  const mark = (e, r, says) => {
    const box = shown(e, r)
    if (box.right - box.left < 3 || box.bottom - box.top < 3 || hidden(e)) return
    if (box.left > W || box.right < 0) {
      faults.add(`out of the window: ${says} ${name(e)}`)
      return
    }
    if (seen(e, (box.left + box.right) / 2, (box.top + box.bottom) / 2)) marks.push({ e, box, says })
  }

  // A sign that lets clicks through is seen all the same.
  const touchable = document.head.appendChild(document.createElement("style"))
  touchable.textContent = "* { pointer-events: auto !important }"

  const pen = document.createElement("canvas").getContext("2d")
  for (const e of document.querySelectorAll("body *")) {
    if (e.closest("iframe, svg *, .monaco-editor, .kt-graph-surface, .sr-only")) continue
    const r = e.getBoundingClientRect()
    const c = style(e)
    const size = parseFloat(c.fontSize)
    if (r.width < 1 || r.height < 1 || r.bottom < 0 || r.top > H) continue
    if (isSign(e) && r.width < 48) mark(e, r, "sign")

    const typed = e.tagName === "INPUT" && /^(text|search|password|number|url)$/.test(e.type)
    const field = typed ? e.value || e.placeholder : ""
    if (field) {
      pen.font = c.font
      const left = r.left + parseFloat(c.paddingLeft)
      const room = r.right - parseFloat(c.paddingRight) - left
      const line = new DOMRect(left, r.top + (r.height - size) / 2, Math.min(room, pen.measureText(field).width), size)
      mark(e, line, `"${field.slice(0, 40)}"`)
    }

    for (const n of e.childNodes) {
      if (n.nodeType !== 3 || !n.data.trim()) continue
      const words = `"${n.data.trim().slice(0, 40)}"`
      const range = document.createRange()
      range.selectNodeContents(n)
      for (const q of range.getClientRects()) mark(e, new DOMRect(q.left, q.top + (q.height - size) / 2, q.width, size), words)
      if (size < 11 && !hidden(e) && !e.closest("[aria-hidden=true]")) faults.add(`${size} px: ${words} ${name(e)}`)
    }
  }
  marks.forEach((a, i) => {
    for (const b of marks.slice(i + 1)) {
      if (a.e.contains(b.e) || b.e.contains(a.e)) continue
      const [left, right] = [Math.max(a.box.left, b.box.left), Math.min(a.box.right, b.box.right)]
      const [top, bottom] = [Math.max(a.box.top, b.box.top), Math.min(a.box.bottom, b.box.bottom)]
      if (right - left <= 2 || bottom - top <= 3) continue
      const both = [a.e, b.e].every((e) => seen(e, (left + right) / 2, (top + bottom) / 2))
      if (both) faults.add(`on each other: ${a.says} ${name(a.e)} and ${b.says} ${name(b.e)}`)
    }
  })
  touchable.remove()

  const page = document.scrollingElement
  if (page.scrollWidth > W + 1) faults.add(`the page is ${page.scrollWidth} px wide in a window of ${W}`)
  return [...faults]
}
