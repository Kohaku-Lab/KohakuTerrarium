/**
 * The parts of the window, `data-region` in the markup: the rail, the tabs, the list of
 * conversations, the conversation, what stands beside it. F6 goes to the next one, Shift+F6
 * to the one before; the focus comes back to where it was there, else to what is marked
 * `data-region-start`, else to its first control. A control that goes away leaves the focus to its part.
 */

import { layerOpen } from "@/platform/keyboard/focus/layers"
import {
  byKeys,
  focusWhole,
  isShown,
  isTextField,
  lastKey,
  lastPressed,
  tabStops,
} from "@/platform/keyboard/focus/stops"

const START = "[data-region-start]"
/** What has a use of its own for F6; Ctrl and Alt lead out of it (`keys/letGo.js`). */
const TAKES_KEYS = ".xterm, [data-takes-keys]"
/** How long a page may take to draw where one starts, and a dialog to close. */
const WAITS_MS = 3000
const CLOSES_MS = 1000

const last = new WeakMap()

/** The parts in view; one that holds others is none itself. */
function regions(root = document) {
  const shown = [...root.querySelectorAll("[data-region]")].filter(
    (one) => isShown(one) && !one.closest("[inert]"),
  )
  return shown.filter((one) => !shown.some((other) => other !== one && one.contains(other)))
}

const startOf = (root) => [...root.querySelectorAll(START)].find(isShown)

function enterRegion(region) {
  const before = last.get(region)
  const to = (before && region.contains(before) && isShown(before) && before) || startOf(region)
  const stop = to || tabStops(region)[0]
  if (stop) stop.focus()
  else focusWhole(region)
}

/** What a key does may take its own control away, as an answer does with the question. */
const ACTS = ["Enter", " ", "Delete", "Escape"]
/** Of these the ones that only write in a text field. */
const WRITES = [" ", "Delete"]
let held = { el: null, regions: [] }
let watching = false

/** The focus fell to nothing with the control that had it: it goes to where the part around it starts. */
function catchFocus() {
  const lost = held.el && !held.el.isConnected && document.activeElement === document.body
  if (!lost || layerOpen()) return false
  const region = held.regions.find(isShown) || document.querySelector("[data-page]")
  held = { el: null, regions: [] }
  if (!region) return false
  const start = startOf(region)
  if (start) start.focus()
  else focusWhole(region)
  return true
}

function watchFocus() {
  if (watching) return
  watching = true
  const until = performance.now() + CLOSES_MS
  const look = () => {
    watching = byKeys() && !catchFocus() && performance.now() < until
    if (watching) requestAnimationFrame(look)
  }
  requestAnimationFrame(look)
}

function onKeydown(event) {
  const writes = WRITES.includes(event.key) && isTextField(event.target)
  if (ACTS.includes(event.key) && !writes) watchFocus()
  if (event.key === "Tab" && catchFocus()) return event.preventDefault()
  if (event.key !== "F6" || event.ctrlKey || event.altKey || event.metaKey) return
  if (event.target.closest?.(TAKES_KEYS) || layerOpen()) return
  const all = regions()
  if (!all.length) return
  event.preventDefault()
  const at = all.findIndex((one) => one.contains(document.activeElement))
  const next = event.shiftKey ? (at < 0 ? -1 : at - 1) : (at + 1) % all.length
  enterRegion(all.at(next))
}

function onFocusin({ target }) {
  const around = []
  for (let at = target; at; at = at.parentElement)
    if (at.matches?.("[data-region]")) around.push(at)
  held = { el: target, regions: around }
  if (around[0]) last.set(around[0], target)
}

/** Returns the function that ends it. */
export function installRegions(root = window) {
  root.addEventListener("keydown", onKeydown, true)
  root.addEventListener("focusin", onFocusin)
  return () => {
    root.removeEventListener("keydown", onKeydown, true)
    root.removeEventListener("focusin", onFocusin)
  }
}

/** Put the focus on the page `el`, and on its `data-region-start` as soon as that is drawn. */
export function enterPage(el) {
  if (el.contains(document.activeElement) && document.activeElement !== el) return
  const start = startOf(el)
  if (start) return start.focus()
  focusWhole(el)
  const looks = new MutationObserver(() => {
    const later = document.activeElement === el && startOf(el)
    if (later) later.focus()
    if (later || document.activeElement !== el) looks.disconnect()
  })
  looks.observe(el, { childList: true, subtree: true })
  setTimeout(() => looks.disconnect(), WAITS_MS)
}

/** `enterPage` for a page that a key opened, once the dialog or menu it was chosen in is gone. */
export function enterOpened(el) {
  if (!byKeys() || lastKey() === "Delete") return
  const until = performance.now() + CLOSES_MS
  const look = () => {
    if (!layerOpen()) enterPage(el)
    else if (performance.now() < until) requestAnimationFrame(look)
  }
  look()
}

/** Put the focus on the page `el` that a tap opened, unless what was tapped is still there or a text field has the focus. */
export function enterTapped(el) {
  if (!el || byKeys() || isTextField(document.activeElement)) return
  const tapped = lastPressed()
  if (tapped && !(tapped.isConnected && isShown(tapped))) focusWhole(el)
}
