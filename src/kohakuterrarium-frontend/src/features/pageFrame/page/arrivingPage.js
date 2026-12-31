/** The text of a page while it still arrives, in pieces that can be shown before the rest is here. */

import { closeWays } from "./closeWays.js"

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
  const { openTag } = closeWays()
  let held = []
  let size = 0
  // The end of what is held, in which a sign may have begun.
  let seam = ""
  let closes = null
  // How much of what is held may go as far as these signs say.
  let ready = 0
  // While a tag in it is open it is looked at again only once there is so much.
  let enough = 0

  const readSigns = (part) => {
    const text = seam + part
    let at = 0
    let to = 0
    for (;;) {
      if (closes) {
        closes.lastIndex = at
        if (!closes.test(text)) break
        at = to = closes.lastIndex
        closes = null
      }
      OPENS.lastIndex = at
      const open = OPENS.exec(text)
      const last = text.lastIndexOf(">", (open ? open.index : text.length) - 1)
      if (last >= at) to = last + 1
      if (!open) break
      at = OPENS.lastIndex
      closes = CLOSES[(open[1] || "").toLowerCase()]
    }
    seam = text.slice(Math.max(at, to, text.length - SEAM))
    if (to) ready = size - text.length + to
  }
  return {
    cut(part) {
      held.push(part)
      size += part.length
      readSigns(part)
      if (!ready || size < enough) return ""
      const whole = held.join("")
      const open = openTag(whole.slice(0, ready))
      const end = open < 0 ? ready : open
      held = [whole.slice(end)]
      size -= end
      ready -= end
      enough = open < 0 ? 0 : 2 * size
      return whole.slice(0, end)
    },
    rest: () => held.join(""),
  }
}

/**
 * A page whose text is given with `add(text)` and ended with `end()`. `whole` resolves to all
 * of it, `text()` is what is here so far, and `piece(n)` resolves to a piece of it, or to null
 * after the last one.
 */
export function arrivingPage() {
  const cutter = createCutter()
  const pieces = []
  const waiting = []
  let taken = -1
  let isWhole = false
  let finish
  const whole = new Promise((done) => (finish = done))

  const give = (text) => {
    const last = pieces.length - 1
    if (last > taken && pieces[last].length + text.length <= ENOUGH) pieces[last] += text
    else if (text) pieces.push(text)
    waiting.splice(0).forEach((look) => look())
  }
  const text = () => pieces.join("")

  return {
    add(part) {
      const piece = cutter.cut(part)
      if (piece) give(piece)
    },
    end() {
      isWhole = true
      give(cutter.rest())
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
 * Begin a page whose text `read(onText)` reads, `onText(text, tag)` hearing each part of it:
 * once its first part is here this gives `{arriving, whole, tag}`. `whole` resolves to the text,
 * or rejects when the reading ends before.
 */
export async function beginPage(read) {
  const arriving = arrivingPage()
  let tag = ""
  let begin
  const begun = new Promise((done) => (begin = done))
  const whole = read((text, its) => {
    tag = its
    arriving.add(text)
    begin()
  }).then(arriving.end)
  // Who has left the page by then does not hear of it.
  whole.catch(() => {})
  await Promise.race([begun, whole])
  return { arriving, whole, tag }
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
