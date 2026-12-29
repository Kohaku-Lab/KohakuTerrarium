/**
 * What lies behind a dialog, a sheet or a page over the page is out of reach while that one
 * is shown: not for a tap, not for Tab, not for the swipes of a screen reader (`inert`).
 * Notices and what floats over the whole app stay (`data-over-all`), and so do the popups of
 * Element Plus and the lines a screen reader says.
 */

import { giveBack, isShown, isTextField, openedFrom } from "@/platform/keyboard/focus/stops"

const OVER_ALL = "[data-over-all]"
const STAYS = '[id^="el-popper-container"], .el-overlay, [role="status"], [role="alert"]'
/** Element Plus dialogs, drawers and message boxes; they take the focus when they open. */
const FOREIGN = ".el-overlay"

/** Element → by how many covers it is held. */
const held = new Map()

function hold(el) {
  if (!held.has(el)) {
    if (el.hasAttribute("inert")) return
    el.setAttribute("inert", "")
  }
  held.set(el, (held.get(el) || 0) + 1)
}

function letGo(el) {
  const left = (held.get(el) || 0) - 1
  if (left > 0) return held.set(el, left)
  if (held.delete(el)) el.removeAttribute("inert")
}

/** What gets the focus once nothing covers it any more. */
let wanted = null

/** Put the focus into `el`, also when a dialog that is just closing still covers it. */
export function focusWhenFree(el) {
  wanted = el?.closest("[inert]") ? el : null
  if (!wanted) el?.focus()
}

function focusWanted() {
  if (!wanted || wanted.closest("[inert]")) return
  const el = wanted
  wanted = null
  if (el.isConnected) el.focus()
}

/** The largest elements of the page that hold none of `kept`. */
function behind(kept) {
  const found = []
  const look = (parent) => {
    for (const el of parent.children) {
      if (kept.includes(el) || (parent === document.body && el.matches(STAYS))) continue
      if (kept.some((one) => el.contains(one))) look(el)
      else found.push(el)
    }
  }
  look(document.body)
  return found
}

/**
 * Cover the page with `el` as long as it is shown. `beside` selects what stays in reach next
 * to it. `field` is a text field that keeps the focus, and with it the keyboard of a touch
 * screen: it stays until the focus leaves it. `onHidden` is told when `el` is hidden or gone.
 * Returns the function that ends it.
 */
export function openCover(el, { beside = "", field = null, onHidden = () => {} } = {}) {
  let out = null

  function hide() {
    const over = [OVER_ALL, beside].filter(Boolean).join(", ")
    out = behind([el, ...(field ? [field] : []), ...document.querySelectorAll(over)])
    out.forEach(hold)
  }
  function show() {
    out?.forEach(letGo)
    out = null
    focusWanted()
  }
  function sync() {
    const shown = isShown(el)
    if (shown === Boolean(out)) return
    if (shown) return hide()
    show()
    onHidden()
  }
  function onBlur() {
    setTimeout(() => {
      if (!field || document.activeElement === field) return
      field.removeEventListener("blur", onBlur)
      field = null
      if (out) (show(), hide())
    })
  }

  hide()
  field?.addEventListener("blur", onBlur)
  const sizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(sync)
  sizes?.observe(el)
  return () => {
    sizes?.disconnect()
    field?.removeEventListener("blur", onBlur)
    field = null
    show()
  }
}

const foreign = new Set()

function onFocusin({ target, relatedTarget }) {
  const el = target.closest?.(FOREIGN)
  if (!el || foreign.has(el)) return
  foreign.add(el)
  const from = openedFrom(relatedTarget)
  // Its first picture does not wait for the whole page behind it.
  requestAnimationFrame(() => setTimeout(() => coverWithForeign(el, from)))
}

function coverWithForeign(el, from) {
  const gone = () => {
    foreign.delete(el)
    const at = document.activeElement
    const lost = (at === document.body || el.contains(at)) && from?.isConnected
    if (lost && !isTextField(from)) giveBack(from)
  }
  if (!isShown(el)) return gone()
  const end = openCover(el, {
    onHidden() {
      end()
      gone()
    },
  })
}

let installed = false

/** Covers the page also for the dialogs of Element Plus. */
export function installCovers() {
  if (installed) return
  installed = true
  window.addEventListener("focusin", onFocusin)
}
