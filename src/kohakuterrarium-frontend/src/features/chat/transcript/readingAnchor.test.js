import { describe, expect, it } from "vitest"

import {
  capturePrependAnchor,
  captureReadingAnchor,
  restorePrependAnchor,
  restoreReadingAnchor,
} from "./readingAnchor"

// jsdom lays nothing out: each element reports the rectangle it is given.
function box(element, top, height) {
  element.getBoundingClientRect = () => ({ top, bottom: top + height, height, left: 0, width: 400 })
  return element
}

function transcript(layout) {
  const viewport = box(document.createElement("div"), 100, 500)
  viewport.scrollTop = 0
  const list = document.createElement("div")
  const messages = layout.map(([top, height]) => {
    const message = box(document.createElement("div"), top, height)
    const paragraph = box(document.createElement("p"), top, height)
    message.appendChild(paragraph)
    list.appendChild(message)
    return { message, paragraph }
  })
  viewport.appendChild(box(list, layout[0][0], 9999))
  document.body.appendChild(viewport)
  return { viewport, messages }
}

describe("captureReadingAnchor", () => {
  it("anchors to the deepest block holding the top line, with the fraction above the top", () => {
    const { viewport, messages } = transcript([
      [-300, 300],
      [-100, 400],
      [320, 200],
    ])
    const anchor = captureReadingAnchor(viewport)
    expect(anchor.element).toBe(messages[1].paragraph)
    expect(anchor.fraction).toBeCloseTo(200 / 400)
    expect(anchor.below).toBe(0)
  })

  it("anchors to the next block, at its distance below the top, when the top is in a gap", () => {
    const { viewport, messages } = transcript([
      [-300, 380],
      [130, 200],
    ])
    const anchor = captureReadingAnchor(viewport)
    expect(anchor.element).toBe(messages[1].message)
    expect(anchor.below).toBe(30)
    expect(anchor.fraction).toBe(0)
  })
})

describe("captureReadingAnchor in a long conversation", () => {
  const ROW = 200
  const open = (scrolled) => {
    const { viewport, messages } = transcript(
      Array.from({ length: 200 }, (_, i) => [100 + i * (ROW + 20) - scrolled, ROW]),
    )
    box(viewport.firstChild, 100 - scrolled, 200 * (ROW + 20)).style.flexDirection = "column"
    // Marks without a height stand between the rows.
    for (const { message } of messages) message.before(box(document.createElement("span"), 0, 0))
    let measured = 0
    for (const child of viewport.firstChild.children) {
      const measure = child.getBoundingClientRect
      const next = child.nextElementSibling
      child.getBoundingClientRect = () => {
        measured += 1
        const at = child.localName === "span" ? next.firstChild.getBoundingClientRect().top : null
        return at === null ? measure() : { top: at, bottom: at, height: 0, left: 0, width: 0 }
      }
    }
    return { anchor: captureReadingAnchor(viewport), messages, measured: () => measured }
  }

  it.each([
    [0, 0, 0, 0],
    [50, 0, 0.25, 0],
    [210, 1, 0, 10],
    [22100, 100, 0.5, 0],
    [43780, 199, 0, 0],
  ])(
    "scrolled by %i it is row %i, found without measuring all",
    (scrolled, at, fraction, below) => {
      const { anchor, messages, measured } = open(scrolled)
      const { message, paragraph } = messages[at]
      expect([message, paragraph]).toContain(anchor.element)
      expect(anchor.fraction).toBeCloseTo(fraction)
      expect(anchor.below).toBe(below)
      expect(measured()).toBeLessThan(30)
    },
  )
})

describe("restoreReadingAnchor", () => {
  it("scrolls so the same fraction of the anchored line is at the top again", () => {
    const { viewport, messages } = transcript([[-100, 400]])
    const anchor = captureReadingAnchor(viewport)
    // The width shrank: the paragraph is now taller and starts lower.
    box(messages[0].paragraph, 40, 800)
    viewport.scrollTop = 1000
    expect(restoreReadingAnchor(viewport, anchor)).toBe(true)
    // The line at fraction 0.5 is now at 40 + 400 = 440; the top is at 100.
    expect(viewport.scrollTop).toBe(1000 + 340)
  })

  it("leaves the scroll alone when nothing moved, and reports a vanished anchor", () => {
    const { viewport, messages } = transcript([[-100, 400]])
    const anchor = captureReadingAnchor(viewport)
    viewport.scrollTop = 321
    expect(restoreReadingAnchor(viewport, anchor)).toBe(true)
    expect(viewport.scrollTop).toBe(321)
    messages[0].paragraph.remove()
    expect(restoreReadingAnchor(viewport, anchor)).toBe(false)
    expect(restoreReadingAnchor(viewport, null)).toBe(false)
  })
})

describe("restorePrependAnchor", () => {
  function reading() {
    const { viewport, messages } = transcript([
      [-300, 300],
      [-100, 400],
    ])
    for (const { message } of messages) message.setAttribute("data-message-key", "k")
    let height = 2000
    Object.defineProperty(viewport, "scrollHeight", { get: () => height })
    viewport.scrollTop = 400
    return { viewport, messages, grow: (px) => (height += px) }
  }

  it("follows the line at the top, whatever was added below the view meanwhile", () => {
    const { viewport, messages, grow } = reading()
    const anchor = capturePrependAnchor(viewport)
    grow(700)
    box(messages[1].paragraph, 400, 400)
    restorePrependAnchor(viewport, anchor)
    expect(viewport.scrollTop).toBe(900)
  })

  it("keeps the distance to the end when the line was drawn anew or grew upwards", () => {
    for (const change of [
      ({ paragraph }) => paragraph.remove(),
      ({ paragraph }) => box(paragraph, -100, 900),
    ]) {
      const { viewport, messages, grow } = reading()
      const anchor = capturePrependAnchor(viewport)
      grow(500)
      change(messages[1])
      restorePrependAnchor(viewport, anchor)
      expect(viewport.scrollTop).toBe(900)
    }
  })

  it("follows the next row when the line was drawn anew while rows below the view left", () => {
    const { viewport, messages, grow } = reading()
    const next = box(document.createElement("div"), 300, 200)
    next.setAttribute("data-message-key", "n")
    messages[1].message.after(next)
    const anchor = capturePrependAnchor(viewport)
    grow(500 - 1200)
    messages[1].paragraph.remove()
    box(next, 800, 200)
    restorePrependAnchor(viewport, anchor)
    expect(viewport.scrollTop).toBe(900)
  })

  it("does not hold on to the status line above the first message", () => {
    const { viewport, messages, grow } = reading()
    messages[0].message.removeAttribute("data-message-key")
    messages[1].message.removeAttribute("data-message-key")
    const anchor = capturePrependAnchor(viewport)
    expect(anchor.line).toBeNull()
    grow(500)
    restorePrependAnchor(viewport, anchor)
    expect(viewport.scrollTop).toBe(900)
  })
})
