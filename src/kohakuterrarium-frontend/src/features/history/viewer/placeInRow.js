import { probeOf } from "@/features/room/model/rows"
import { cssZoom } from "@/platform/textSize/cssZoom"

const SHOWN_MS = 2200

/** The words on the screen in `row` without their spaces, and where each character is. */
function lettersOf(row) {
  const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT)
  const places = []
  let text = ""
  while (walker.nextNode()) {
    const node = walker.currentNode
    for (const { 0: word, index } of node.data.matchAll(/\S/g)) {
      const letter = word.toLowerCase()
      text += letter
      for (let i = 0; i < letter.length; i++) places.push({ node, at: index })
    }
  }
  return { text, places }
}

/**
 * Where in the drawn `row` a found `text` is, `{ node, at }`: the card of the call `callId`, else
 * the first of the searched `words` in it, a text node and the offset there. Null without one.
 */
export function placeInRow(row, { text, words = [], callId = "" }) {
  const cards = [...row.querySelectorAll("[data-calls]")]
  const card = cards.findLast((one) => one.dataset.calls.split("\n").includes(callId))
  if (callId) return card ? { node: card, at: 0 } : null
  const { text: letters, places } = lettersOf(row)
  const from = Math.max(0, letters.indexOf(probeOf(text).toLowerCase()))
  const ats = words.map((word) => letters.indexOf(word.toLowerCase(), from))
  const first = Math.min(...ats.filter((at) => at >= 0))
  return places[Number.isFinite(first) ? first : from] || null
}

/** Scroll `view` down to `place` where it is not in its upper part, and light it for a moment. */
export function showPlace(view, { node, at }) {
  const range = document.createRange()
  range.setStart(node, at)
  range.setEnd(node, at + 1)
  const top = range.getBoundingClientRect().top - view.getBoundingClientRect().top
  const height = view.getBoundingClientRect().height
  if (top < 0 || top > height * 0.7) view.scrollTop += (top - height / 4) / cssZoom(view)
  const element = node.nodeType === Node.TEXT_NODE ? node.parentElement : node
  const wash = "var(--kg-wash-iolite)"
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
  element.animate?.(
    [{ background: wash }, { background: wash, offset: 0.6 }, { background: "transparent" }],
    { duration: SHOWN_MS, easing: still ? "step-end" : "ease" },
  )
}
