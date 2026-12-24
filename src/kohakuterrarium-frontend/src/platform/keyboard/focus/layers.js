/**
 * What lies over the page: dialogs, sheets and menus, in the order they opened. The focus
 * goes into a new one, Tab stays in the topmost, Escape closes only that one, and the focus
 * goes back to where it was. A dialog or sheet also covers what lies behind it (`covers.js`).
 * An Element Plus popup over a layer keeps its own keys.
 *
 * A `page` over the page covers too and gets the focus, but keeps no keys: Tab leaves it for
 * what stands beside it, F6 goes round, and Escape is its own.
 */

import { installCovers, openCover } from "@/platform/keyboard/focus/covers"
import { openPopups, popupOpen } from "@/platform/keyboard/focus/popups"
import {
  giveBack,
  isShown,
  isTextField,
  openedFrom,
  tabStops,
} from "@/platform/keyboard/focus/stops"

const layers = []

/** A field that uses Escape itself: an open list of suggestions, a name being edited. */
const KEEPS_ESCAPE = 'input[aria-expanded="true"], [data-keeps-escape]'

const MODAL = '[aria-modal="true"]'

const topmost = () => {
  const top = layers.findLast(({ el }) => isShown(el))
  return top?.page ? undefined : top
}

/** Whether something lies over the page and keeps the focus. */
export const layerOpen = () => Boolean(topmost()) || popupOpen()

const covered = (layer) => openPopups().some((popup) => !layer.below.has(popup))

function onEscape(event) {
  if (event.key !== "Escape") return
  const layer = topmost()
  if (!layer?.close || covered(layer)) return
  if (event.target instanceof Element && event.target.closest(KEEPS_ESCAPE)) return
  event.preventDefault()
  event.stopImmediatePropagation()
  layer.close()
}

function onTab(event) {
  if (event.key !== "Tab" || event.defaultPrevented || event.ctrlKey || event.altKey) return
  const layer = topmost()
  if (!layer || covered(layer)) return
  const { el } = layer
  const at = document.activeElement
  const stops = tabStops(el)
  const [first, last] = [stops[0] || el, stops.at(-1) || el]
  const leaves = event.shiftKey ? at === first || at === el : at === last
  if (el.contains(at) && !leaves) return
  event.preventDefault()
  ;(event.shiftKey ? last : first).focus()
}

/** The keyboard of a touch screen comes and goes with the focus of a field: it is left as it is. */
const bringsKeyboard = (el) => isTextField(el) && window.matchMedia?.("(pointer: coarse)").matches

/** Where the focus was before `layer`, or before the one it was opened from; one that is gone, when nothing else is left. */
function origin(layer) {
  const before = layer.before === document.body ? null : layer.before
  if (before?.isConnected) return before
  return (layer.from && origin(layer.from)) || before
}

function enter({ el, menu }) {
  const at = document.activeElement
  if (!el.isConnected || el.contains(at) || bringsKeyboard(at)) return
  const first = menu && tabStops(el)[0]
  if (!first && !el.hasAttribute("tabindex")) el.tabIndex = -1
  ;(first || el).focus({ preventScroll: true })
}

let installed = false

/** Listens for Escape and Tab from here on; who listens on the window later hears no Escape of a layer. */
export function installLayers() {
  if (installed) return
  installed = true
  installCovers()
  window.addEventListener("keydown", onEscape, true)
  window.addEventListener("keydown", onTab)
}

/**
 * Put `el` on top. `close` is what Escape does, without it nothing; a `menu` gets the focus
 * on its first row, everything else as a whole. A `page` may leave what `beside` selects in
 * reach. Returns the function that takes it away again.
 */
export function openLayer({ el, close = null, menu = false, page = false, beside = "" }) {
  installLayers()
  const at = document.activeElement
  const before = openedFrom(at)
  const from = layers.findLast((one) => one.el.contains(before))
  const layer = { el, close, menu, page, before, from, below: new Set(openPopups()) }
  layers.push(layer)
  const covers = page || el.matches(MODAL) || el.querySelector(MODAL)
  const uncover = covers && openCover(el, { beside, field: bringsKeyboard(at) ? at : null })
  queueMicrotask(() => layers.includes(layer) && enter(layer))
  return () => {
    const at = document.activeElement
    const held = !at || at === document.body || el.contains(at)
    if (uncover) uncover()
    const wasTop = layers.at(-1) === layer
    layers.splice(layers.indexOf(layer), 1)
    const back = held && wasTop && origin(layer)
    if (back && !bringsKeyboard(back)) giveBack(back)
  }
}
