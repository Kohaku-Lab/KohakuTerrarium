/**
 * The browser's Back, for everything that can be left one level at a time:
 * what lies on top of a page (a sheet, the drawer, a dialog) and, on phones,
 * the pages behind it. Each level is one history entry at the same address,
 * numbered in `history.state`; Back lands on the entry below and the top level
 * closes. Closing it any other way takes its entry back, and one that replaces
 * another in the same moment takes over its entry.
 *
 * This module is the only writer of these entries.
 */

import { visitPage } from "@/platform/navigation/stack"

const DEPTH = "ktDepth"
const PAGES = "ktPages"
// A traversal normally answers within a frame; past this the count is taken as it stands.
const TRAVERSAL_MS = 1000
const GESTURES = ["click", "touchend", "keydown"]

const overlays = []
let pages = null
let onPage = null
let traversing = null
let syncTimer = null
let listening = false
// Whether this page was used since it loaded, and the entries left alone until then.
let used = false
let spare = 0

const depth = () => Math.max(0, window.history.state?.[DEPTH] || 0)
const levels = () => (pages ? pages.length - 1 : 0) + overlays.reduce((n, o) => n + o.levels, 0)

// Chrome's Back skips an entry that the page left without ever being touched.
const mayAdd = () => navigator.userActivation?.hasBeenActive ?? true
// Until then an entry too many may belong to a window that a reload opens again.
const mayDrop = () => used || mayAdd()

/** The entry's own fields, without ours when there is nothing to say. */
function stateAt(level) {
  const { [DEPTH]: _depth, [PAGES]: _pages, ...own } = window.history.state || {}
  if (level > 0) own[DEPTH] = level
  if (pages) own[PAGES] = [...pages]
  return own
}

/** Bring the number of history entries in line with what is open. */
function sync() {
  syncTimer = null
  if (traversing !== null) return
  const extra = depth() - levels()
  spare = mayDrop() ? 0 : Math.max(0, extra)
  if (spare) return
  if (extra > 0) {
    traversing = setTimeout(settle, TRAVERSAL_MS)
    window.history.go(-extra)
    return
  }
  if (extra < 0 && !mayAdd()) return
  for (let at = depth(); at < levels(); at += 1) {
    window.history.pushState(stateAt(at + 1), "")
  }
  const saved = window.history.state?.[PAGES]
  if (String(saved ?? "") !== String(pages ?? "")) {
    window.history.replaceState(stateAt(depth()), "")
  }
}

function settle() {
  clearTimeout(traversing)
  traversing = null
  scheduleSync()
}

// Later than the current update, so a sheet opened from another counts as its replacement.
function scheduleSync() {
  if (syncTimer === null) syncTimer = setTimeout(sync, 0)
}

function onPopState() {
  if (traversing !== null) {
    settle()
    return
  }
  used = true
  let over = levels() - depth() + spare
  spare = 0
  // From the top down; one that refuses to close stays open and gets its entry again.
  for (const overlay of [...overlays].reverse()) {
    for (let level = overlay.levels; level > 0 && over > 0; level -= 1, over -= 1) overlay.close()
  }
  if (pages && over > 0) {
    pages = pages.slice(0, Math.max(1, pages.length - over))
    onPage(pages[pages.length - 1])
  }
  scheduleSync()
}

function onGesture() {
  used = true
  if (depth() !== levels()) scheduleSync()
}

function listen() {
  if (listening) return
  listening = true
  window.addEventListener("popstate", onPopState)
  for (const type of GESTURES) window.addEventListener(type, onGesture, { capture: true })
}

/** Put `overlay` ({close, levels}) on top, or count its levels again. */
export function openOverlay(overlay) {
  listen()
  if (!overlays.includes(overlay)) overlays.push(overlay)
  scheduleSync()
}

export function closeOverlay(overlay) {
  const at = overlays.indexOf(overlay)
  if (at < 0) return
  overlays.splice(at, 1)
  scheduleSync()
}

/** The pages saved with the current entry, for a reload. */
export function savedPages() {
  return window.history.state?.[PAGES]
}

/** Keep `next` as the pages Back walks through; `show(id)` is called when it does. Null stops it. */
export function setPages(next, show = onPage) {
  listen()
  pages = next && [...next]
  onPage = show
  scheduleSync()
}

/** Put the pages of an earlier `currentPages()` behind `id`, as if nothing was opened between them. */
export function returnToPages(earlier, id) {
  if (pages && earlier) setPages(visitPage(earlier, id))
}

/** Go back one page, as the browser's Back would with nothing over the page. False when there is none behind. */
export function backOnePage() {
  if (!pages || pages.length < 2) return false
  pages = pages.slice(0, -1)
  onPage(pages[pages.length - 1])
  scheduleSync()
  return true
}

export const currentPages = () => pages && [...pages]

export function _resetTouchHistoryForTests() {
  overlays.length = 0
  pages = onPage = null
  clearTimeout(traversing)
  clearTimeout(syncTimer)
  traversing = syncTimer = null
  listening = used = false
  spare = 0
  window.removeEventListener("popstate", onPopState)
  for (const type of GESTURES) window.removeEventListener(type, onGesture, { capture: true })
}
