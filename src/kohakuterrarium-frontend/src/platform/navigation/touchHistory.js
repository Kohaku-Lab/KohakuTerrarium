/**
 * The browser's Back, for everything that can be left one level at a time:
 * what lies on top of a page (a sheet, the drawer, a dialog) and the pages
 * behind it. Each level is one history entry at the same address, numbered in
 * `history.state` and holding the pages up to its own; Back lands on the entry
 * below and the top level closes. Closing it any other way takes its entry
 * back, and one that replaces another in the same moment takes over its entry.
 * Forward leads on to the pages of the entry it lands on, where the shell
 * says how (`onward`).
 *
 * This module is the only writer of these entries.
 */

import { ref } from "vue"

const DEPTH = "ktDepth"
const PAGES = "ktPages"
const DROPPED = "ktDropped"
// Browsers keep 50 entries; more pages than those cannot be taken back at once.
const KEPT_PAGES = 30
// A traversal normally answers within a frame; past this the count is taken as it stands.
const TRAVERSAL_MS = 1000
// A page that is still there this long after it began to load again stays.
const LEAVING_MS = 30_000
const GESTURES = ["click", "touchend", "keydown"]

/** Whether the page is being loaded again: what somebody types into it now is lost. */
export const isLeaving = ref(false)

const overlays = []
let pages = null
let nav = null
// How many entries stand below the one of the first of `pages`.
let dropped = 0
let traversing = null
// Whether the last traversal led nowhere.
let stuck = false
// Set while the page loads again, and what loads it once the traversal has answered.
let leaving = null
let load = null
let syncTimer = null
let listening = false
// Whether this page was used since it loaded, and the entries left alone until then.
let used = false
let spare = 0

const depth = () => Math.max(0, window.history.state?.[DEPTH] || 0)
const savedDropped = () => Math.max(0, window.history.state?.[DROPPED] || 0)
const levels = () =>
  (pages ? dropped + pages.length - 1 : 0) + overlays.reduce((n, o) => n + o.levels, 0)

// Chrome's Back skips an entry that the page left without ever being touched.
const mayAdd = () => navigator.userActivation?.hasBeenActive ?? true
// Until then an entry too many may belong to a window that a reload opens again.
const mayDrop = () => used || mayAdd()

/** The entry's own fields, without ours when there is nothing to say. */
function stateAt(level) {
  const { [DEPTH]: _depth, [PAGES]: _p, [DROPPED]: _d, ...own } = window.history.state || {}
  if (level > 0) own[DEPTH] = level
  if (pages) own[PAGES] = pages.slice(0, Math.max(1, level - dropped + 1))
  if (pages && dropped) own[DROPPED] = dropped
  return own
}

/** The address of the entry `level`, which names its page where the shell gives that one. */
function addressAt(level) {
  const { pathname, search, hash } = window.location
  if (!pages || !nav?.address) return pathname + search + hash
  const id = pages[Math.min(Math.max(0, level - dropped), pages.length - 1)]
  return nav.address(id)
}

/** Bring the number of history entries in line with what is open. */
function sync() {
  syncTimer = null
  if (traversing !== null) return
  const extra = depth() - levels()
  spare = mayDrop() && leaving === null ? 0 : Math.max(0, extra)
  if (spare) return
  if (extra > 0) {
    traversing = setTimeout(giveUp, TRAVERSAL_MS)
    window.history.go(-extra)
    return
  }
  if (extra < 0 && !mayAdd()) return
  for (let at = depth(); at < levels(); at += 1) {
    window.history.pushState(stateAt(at + 1), "", addressAt(at + 1))
  }
  const saved = window.history.state?.[PAGES]
  const { pathname, search, hash } = window.location
  const address = addressAt(depth())
  if (
    String(saved ?? "") !== String(pages ?? "") ||
    savedDropped() !== (pages ? dropped : 0) ||
    address !== pathname + search + hash
  ) {
    window.history.replaceState(stateAt(depth()), "", address)
  }
}

function settle() {
  clearTimeout(traversing)
  traversing = null
  const waiting = load
  load = null
  waiting?.()
  scheduleSync()
}

/**
 * Call `reload()`, which loads the page again. A browser gives a load up for a traversal, so
 * one that is under way ends first and no other begins while the page is still there.
 */
export function leavePage(reload) {
  clearTimeout(leaving)
  isLeaving.value = true
  leaving = setTimeout(() => {
    leaving = null
    isLeaving.value = false
    scheduleSync()
  }, LEAVING_MS)
  if (traversing === null) reload()
  else load = reload
}

/** No answer came. When the entries to take back are no longer there, the count goes on without them. */
function giveUp() {
  if (stuck && pages) dropped += Math.max(0, depth() - levels())
  stuck = !stuck
  settle()
}

// Later than the current update, so a sheet opened from another counts as its replacement.
function scheduleSync() {
  if (syncTimer === null) syncTimer = setTimeout(sync, 0)
}

function onPopState() {
  if (traversing !== null) {
    stuck = false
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
  if (pages && over > 0 && (over < pages.length || !dropped)) {
    pages = pages.slice(0, Math.max(1, pages.length - over))
    nav.show(pages[pages.length - 1])
  } else if (pages && over !== 0 && !takeSaved() && over > 0) {
    pages = pages.slice(0, 1)
    dropped = depth()
    nav.show(pages[0])
  }
  scheduleSync()
}

/** Go on from the pages of the entry the browser landed on; false when there is nothing to show of them. */
function takeSaved() {
  const saved = savedPages()
  const next = Array.isArray(saved) && nav.onward?.(saved)
  if (!next?.length) return false
  const below = savedDropped()
  if (String(next) === String(pages) && below === dropped) return true
  pages = next
  dropped = below
  nav.show(pages[pages.length - 1])
  return true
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

/**
 * Keep `next` as the pages Back walks through; null stops it. `how` is the way of the shell:
 * `show(id)` is called when Back leads to a page, `visit(pages, id)` says which pages stand
 * behind one that is opened, and `onward(saved)`, where Forward leads on, which of the pages of
 * an entry are still there. `address(id)`, where given, is what the browser shows for a page.
 */
export function setPages(next, how = nav) {
  listen()
  if (!next) dropped = 0
  else if (!pages) dropped = savedDropped()
  pages = next && [...next]
  nav = how
  const extra = pages ? pages.length - KEPT_PAGES : 0
  if (extra > 0) {
    pages = pages.slice(extra)
    dropped += extra
  }
  scheduleSync()
}

/** Put the pages of an earlier `currentPages()` behind `id`, as if nothing was opened between them. */
export function returnToPages(earlier, id) {
  if (pages && earlier) setPages(nav.visit(earlier, id))
}

/** Go back one page, as the browser's Back would with nothing over the page. False when there is none behind. */
export function backOnePage() {
  if (!pages || pages.length < 2) return false
  pages = pages.slice(0, -1)
  nav.show(pages[pages.length - 1])
  scheduleSync()
  return true
}

export const currentPages = () => pages && [...pages]

/** Whether Back leads through pages in the shell shown now. */
export const keepsPages = () => pages !== null

export function _resetTouchHistoryForTests() {
  overlays.length = 0
  pages = nav = null
  dropped = 0
  stuck = false
  for (const timer of [traversing, syncTimer, leaving]) clearTimeout(timer)
  traversing = syncTimer = leaving = load = null
  listening = used = isLeaving.value = false
  spare = 0
  window.removeEventListener("popstate", onPopState)
  for (const type of GESTURES) window.removeEventListener(type, onGesture, { capture: true })
}
