/** The text of a page while it still arrives, in pieces that can be shown before the rest is here. */

// Text in which a tag is no tag, and its end; as in `withGems`.
const OPENS = /<!--|<(script|style|textarea|title)(?=\W)/gi
const CLOSES = {
  "": /-->/g,
  script: /<\/script\s*>/gi,
  style: /<\/style\s*>/gi,
  textarea: /<\/textarea\s*>/gi,
  title: /<\/title\s*>/gi,
}
// More than such a sign has: one may stand at the seam of two parts.
const SEAM = 64
// Up to here a piece grows while nobody has taken it; the frame gets no more at once.
const ENOUGH = 512 * 1024

/**
 * Cuts a text that comes in parts, only where no tag, comment, script or style is open: what is
 * then done to each piece (`pieceText`) gives the same as when it is done to the whole.
 * `cut(part)` gives the text that is ready, `rest()` what is held at the end.
 */
export function createCutter() {
  let held = []
  // The end of what is held, in which a sign may have begun.
  let seam = ""
  let closes = null
  return {
    cut(part) {
      const text = seam + part
      let at = 0
      let ready = 0
      for (;;) {
        if (closes) {
          closes.lastIndex = at
          if (!closes.test(text)) break
          at = ready = closes.lastIndex
          closes = null
        }
        OPENS.lastIndex = at
        const open = OPENS.exec(text)
        const last = text.lastIndexOf(">", (open ? open.index : text.length) - 1)
        if (last >= at) ready = last + 1
        if (!open) break
        at = OPENS.lastIndex
        closes = CLOSES[(open[1] || "").toLowerCase()]
      }
      seam = text.slice(Math.max(at, ready, text.length - SEAM))
      held.push(part)
      if (!ready) return ""
      const whole = held.join("")
      const end = whole.length - text.length + ready
      held = [whole.slice(end)]
      return whole.slice(0, end)
    },
    rest: () => held.join(""),
  }
}

/**
 * A page whose text is given with `add(text)` and ended with `end()`. `whole` resolves to all
 * of it, `text()` is what is here so far, and `piece(n)` resolves to `{text, framed}`, or to
 * null after the last one. `framed`: the page has a frame with a text of its own, up to this
 * piece; a page may close its shadows only for that, so one is held until it is known.
 */
export function arrivingPage() {
  const cutter = createCutter()
  const pieces = []
  const waiting = []
  let taken = -1
  let framed = false
  let held = []
  let hasShadow = false
  let isWhole = false
  let finish
  const whole = new Promise((done) => (finish = done))

  const give = (text) => {
    const last = pieces.length - 1
    if (last > taken && pieces[last].text.length + text.length <= ENOUGH) {
      pieces[last] = { text: pieces[last].text + text, framed }
    } else if (text) pieces.push({ text, framed })
    waiting.splice(0).forEach((look) => look())
  }
  const ready = (text) => {
    framed ||= /srcdoc/i.test(text)
    hasShadow ||= /shadowrootmode/i.test(text)
    held.push(text)
    if (!framed && hasShadow) return
    give(held.join(""))
    held = []
  }
  const text = () => pieces.map((piece) => piece.text).join("")

  return {
    add(part) {
      const piece = cutter.cut(part)
      if (piece) ready(piece)
    },
    end() {
      ready(cutter.rest())
      isWhole = true
      give(held.join(""))
      const all = text()
      finish(all)
      return all
    },
    whole,
    text,
    async piece(n) {
      while (n >= pieces.length && !isWhole) await new Promise((look) => waiting.push(look))
      if (n >= pieces.length) return null
      taken = Math.max(taken, n)
      return pieces[n]
    },
  }
}

/**
 * Answers the frame that asks for a page (see `arrivePage`): `next({piece, from})` resolves to
 * the text from there on, `{piece, from, text, names, next}`, `next` being where it goes on, or
 * null at the end; to nothing for a place that the frame cannot have come to. `clean(piece)`
 * makes of a piece what may stand in the frame, `{text, names}`, in their order.
 */
export function pageFeed(page, clean) {
  const cleaned = []
  const at = (n) => {
    cleaned[n] ??= Promise.all([page.piece(n), cleaned[n - 1]]).then(
      ([piece]) => piece && clean(piece),
    )
    return cleaned[n]
  }
  return async function next({ piece, from }) {
    if (!Number.isInteger(piece) || piece < 0 || piece > cleaned.length) return null
    if (!Number.isInteger(from) || from < 0) return null
    const found = await at(piece)
    if (!found) return { piece, from, text: "", names: {}, next: null }
    const end = from + ENOUGH
    const goesOn = end < found.text.length
    return {
      piece,
      from,
      text: found.text.slice(from, end),
      names: from ? {} : found.names,
      next: goesOn ? { piece, from: end } : { piece: piece + 1, from: 0 },
    }
  }
}
