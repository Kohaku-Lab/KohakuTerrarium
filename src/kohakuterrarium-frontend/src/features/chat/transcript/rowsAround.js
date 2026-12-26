/**
 * The part of a conversation that is mounted around a reader who is above its
 * end: rows below follow as they scroll down, rows far below leave as they
 * scroll up, and once they rest, rows far from them on either side leave.
 * `rows` is what `useChatRenderWindow` gives.
 *
 * `view()` is the scrolling element while it is shown, `end(el)` where its text
 * ends, `ahead()` how many px below the view stay mounted, `slow()` whether the
 * computer mounts rows slowly, `idle.run/stop` waits for a moment without work,
 * and `moved(el)` is told of an offset that this changed.
 */

import { nextTick } from "vue"

import {
  findRenderWindowEnd,
  findRenderWindowStart,
} from "@/features/chat/transcript/chatRenderWindow"
import {
  captureReadingAnchor,
  restoreReadingAnchor,
} from "@/features/chat/transcript/readingAnchor"
import { cssZoom, moveView } from "@/platform/textSize/cssZoom"

// What is mounted on each side of a row the view goes to, and at a time after that.
const FIRST = { unitBudget: 40, messageLimit: 6 }
const STEP = { unitBudget: 30, messageLimit: 4 }
// What stays mounted on each side of a reader who rests.
const KEPT = { unitBudget: 500, messageLimit: 100 }
const KEPT_SLOW = { unitBudget: 125, messageLimit: 20 }
const REST_MS = 600
// Fewer rows than this are not worth a change.
const WORTH = 20
// How many rows leave in one frame, on each side.
const LEAVING = 12

/** The key of the row of `message`. */
export const idOf = (message) => String(message?.id ?? message?.eventId ?? message?.clientId)
const rowOf = (node) =>
  (node?.nodeType === 1 ? node : node?.parentElement)?.closest("[data-message-key]")

/** The row at the top of the view as `{ id, offset }`, `offset` in px of the view, or null. */
export function placeOf(el, anchor) {
  if (!anchor || !el.contains(anchor.element)) return null
  const row = rowOf(anchor.element) || el.querySelector("[data-message-key]")
  if (!row) return null
  const offset = row.getBoundingClientRect().top - el.getBoundingClientRect().top
  return { id: row.dataset.messageKey, offset: offset / cssZoom(el) }
}

export function createRowsAround({ messages, rows, view, end, ahead, slow, moved, idle }) {
  // A timer function of the browser runs only by itself, not as part of an object.
  const { run: whenIdle, stop: notWhenIdle } = idle
  const { showRows, windowEnd, windowStart } = rows
  const indexOf = (id) => messages.value.findIndex((message) => idOf(message) === id)
  // A message without a row of its own has only its mark.
  const nodeOf = (el, id) =>
    el?.querySelector(`[data-message-key="${CSS.escape(id)}"]`) ||
    el?.querySelector(`[data-message-id="${CSS.escape(id)}"]`)
  const hidesEnd = () => windowEnd.value < messages.value.length
  const earlier = (from, step) =>
    findRenderWindowStart(messages.value, from, { ...step, minMessages: 1 })
  const later = (from, step) => findRenderWindowEnd(messages.value, from, step)

  /** Mount the rows around the one at `index` alone. */
  const showAround = (index) => showRows(earlier(index, FIRST), later(index, FIRST))

  /** Mount more on both sides of row `id` until a view fits above it and two below. */
  async function makeRoom(id) {
    for (;;) {
      const el = view()
      const row = nodeOf(el, id)
      if (!row) return
      const height = el.getBoundingClientRect().height
      const box = row.getBoundingClientRect()
      const list = el.firstElementChild.getBoundingClientRect()
      const above = windowStart.value > 0 && box.top - list.top < height
      const below = hidesEnd() && list.bottom - box.bottom < 2 * height
      if (!above && !below) return
      showRows(
        above ? earlier(windowStart.value, STEP) : windowStart.value,
        below ? later(windowEnd.value, STEP) : windowEnd.value,
      )
      await nextTick()
    }
  }

  /** Put row `id` back at `offset`; false when it is not mounted. */
  function putBack({ id, offset }) {
    const el = view()
    const row = nodeOf(el, id)
    if (!row) return false
    const at = row.getBoundingClientRect().top - el.getBoundingClientRect().top
    moveView(el, at / cssZoom(el) - offset)
    moved(el)
    return true
  }

  let frame = null
  let waiting = null
  let resting = null
  // When the reader last scrolled.
  let scrolledAt = 0
  // The offset the view has while far rows leave it; null while none do.
  let still = null
  // How many rows were mounted when it was last looked whether some are far below.
  let counted = 0
  function stop() {
    still = null
    counted = 0
    if (frame !== null) cancelAnimationFrame(frame)
    if (waiting !== null) notWhenIdle(waiting)
    if (resting !== null) clearTimeout(resting)
    frame = waiting = resting = null
  }

  /** Mount what comes next below the view, some rows in each frame, then the rest while idle. */
  function follow() {
    const el = view()
    if (!el || frame !== null || !hidesEnd()) return
    if (end(el) - el.scrollTop - el.clientHeight < ahead()) {
      showRows(windowStart.value, later(windowEnd.value, STEP))
      frame = requestAnimationFrame(() => {
        frame = null
        follow()
      })
    } else if (waiting === null && !slow() && windowEnd.value < far(el).last) {
      waiting = whenIdle(() => {
        waiting = null
        if (view() === el && hidesEnd()) showRows(windowStart.value, later(windowEnd.value, STEP))
        nextTick(follow)
      })
    }
  }

  /** The first row and the end of those that stay for a reader who rests here. */
  function far(el) {
    const place = placeOf(el, captureReadingAnchor(el))
    const at = place ? indexOf(place.id) : -1
    if (at < 0) return { first: windowStart.value, last: windowEnd.value }
    const kept = slow() ? KEPT_SLOW : KEPT
    // What scrolling would mount again at once stays, however short the rows are.
    const view = el.getBoundingClientRect()
    const reach = 2 * ahead() * cssZoom(el)
    const near = [...el.querySelectorAll("[data-message-key]")].filter((row) => {
      const box = row.getBoundingClientRect()
      return box.bottom > view.top - reach && box.top < view.bottom + reach
    })
    const nearAt = near.length ? indexOf(near[0].dataset.messageKey) : at
    const nearEnd = near.length ? indexOf(near.at(-1).dataset.messageKey) + 1 : at
    return {
      first: Math.min(earlier(at, kept), nearAt < 0 ? at : nearAt),
      last: Math.max(later(at, kept), nearEnd),
    }
  }

  // A selection or a box somebody writes in keeps its row.
  function inUse(el, first, last) {
    const chosen = document.getSelection()
    const nodes = [document.activeElement]
    if (chosen && !chosen.isCollapsed) nodes.push(chosen.anchorNode, chosen.focusNode)
    return nodes.some((node) => {
      const row = node && el.contains(node) && rowOf(node)
      const at = row ? indexOf(row.dataset.messageKey) : first
      return at < first || at >= last
    })
  }

  /**
   * Rows came above a reader who scrolls: as many of those far below leave, and some more.
   * True when that is enough for one frame, as it is on a slow computer.
   */
  function leaveBelow() {
    const el = view()
    if (!el) return false
    const count = windowEnd.value - windowStart.value
    if (count < counted + LEAVING) {
      counted = Math.min(counted, count)
      return false
    }
    counted = count
    const { last } = far(el)
    if (windowEnd.value - last < LEAVING || inUse(el, windowStart.value, last)) return false
    showRows(windowStart.value, Math.max(last, windowEnd.value - 2 * LEAVING))
    counted = windowEnd.value - windowStart.value
    return slow()
  }

  async function tidy() {
    resting = null
    const left = scrolledAt + REST_MS - performance.now()
    if (left > 0) return void (resting = setTimeout(tidy, left))
    const el = view()
    if (!el) return
    const { first, last } = far(el)
    const above = first - windowStart.value >= WORTH
    const below = windowEnd.value - last >= WORTH
    if ((!above && !below) || inUse(el, first, last)) return
    const count = messages.value.length
    still = el.scrollTop
    // Each step looks first whether the reader went on: the event of a scroll comes later.
    while (view() === el && el.scrollTop === still && messages.value.length === count) {
      const start = above ? Math.min(first, windowStart.value + LEAVING) : windowStart.value
      const end = below ? Math.max(last, windowEnd.value - LEAVING) : windowEnd.value
      if (start === windowStart.value && end === windowEnd.value) {
        still = null
        return follow()
      }
      const line = above ? captureReadingAnchor(el) : null
      showRows(start, end)
      await nextTick()
      if (view() !== el || still === null) break
      if (line && restoreReadingAnchor(el, line)) moved(el)
      still = el.scrollTop
      await new Promise(requestAnimationFrame)
    }
    still = null
    if (view() === el) resting ??= setTimeout(tidy, REST_MS)
  }

  /** The reader scrolled: look below, and tidy up once they rest. */
  function scrolled() {
    if (still !== null) {
      if (view()?.scrollTop === still) return
      still = null
    }
    follow()
    scrolledAt = performance.now()
    resting ??= setTimeout(tidy, REST_MS)
  }

  /** Messages came at the end: a reader who rests above keeps no more rows for them. */
  function arrived() {
    if (view()) resting ??= setTimeout(tidy, REST_MS)
  }

  return {
    arrived,
    follow,
    hidesEnd,
    indexOf,
    leaveBelow,
    makeRoom,
    putBack,
    scrolled,
    showAround,
    stop,
  }
}
