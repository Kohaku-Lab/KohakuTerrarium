/**
 * The browser's Back closes what lies on top of the page: a phone sheet or
 * page, the drawer, a dialog. Each open one stands for one extra history
 * entry at the same address, marked with its depth in `history.state`, so
 * Back lands on the entry below and the top one closes. Closing it any other
 * way takes its entry back. One that replaces another in the same moment
 * takes over its entry.
 */

import { onActivated, onBeforeUnmount, onDeactivated, toValue, watch } from "vue"

const DEPTH = "ktOverlay"
// A traversal normally answers within a frame; past this the count is taken as it stands.
const TRAVERSAL_MS = 1000

const open = []
let base = 0
let traversing = null
let syncTimer = null
let listening = false

const depth = () => Math.max(0, (window.history.state?.[DEPTH] || 0) - base)

/** Bring the number of history entries in line with what is open. */
function sync() {
  syncTimer = null
  if (traversing !== null) return
  const extra = depth() - open.length
  if (extra > 0) {
    traversing = setTimeout(settle, TRAVERSAL_MS)
    window.history.go(-extra)
    return
  }
  for (let at = depth(); at < open.length; at += 1) {
    window.history.pushState({ ...window.history.state, [DEPTH]: base + at + 1 }, "")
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
  // From the top down; one that refuses to close stays open and gets its entry again.
  for (const entry of open.slice(depth()).reverse()) entry.close()
  scheduleSync()
}

function add(entry) {
  if (!listening) {
    listening = true
    // A reload keeps the entries of what was open before it; count from there.
    base = window.history.state?.[DEPTH] || 0
    window.addEventListener("popstate", onPopState)
  }
  if (!open.includes(entry)) open.push(entry)
  scheduleSync()
}

function remove(entry) {
  const at = open.indexOf(entry)
  if (at < 0) return
  open.splice(at, 1)
  scheduleSync()
}

/**
 * Let Back call `close` while the component is mounted and shown, or only
 * while `isOpen` (a ref or getter) is true when given.
 */
export function useBackClose(close, isOpen = true) {
  const entry = { close }
  let shown = true
  const update = () => (shown && toValue(isOpen) ? add(entry) : remove(entry))
  watch(() => Boolean(toValue(isOpen)), update, { immediate: true })
  onActivated(() => {
    shown = true
    update()
  })
  onDeactivated(() => {
    shown = false
    update()
  })
  onBeforeUnmount(() => remove(entry))
}

export function _resetBackCloseForTests() {
  open.length = 0
  base = 0
  clearTimeout(traversing)
  clearTimeout(syncTimer)
  traversing = syncTimer = null
  listening = false
  window.removeEventListener("popstate", onPopState)
}
