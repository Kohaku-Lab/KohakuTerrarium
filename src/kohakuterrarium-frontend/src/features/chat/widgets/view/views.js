/**
 * What of this window a creature may show in another way (``kt.view``).
 *
 * A mounted view registers ``{id, owner, settings(), mark(), keep()}``. ``owner`` is the
 * chat scope it belongs to; a view without one is never registered. ``settings()`` is
 * what can be changed now, by name: ``{values, now, set(value), said(value), brings}``,
 * where ``said`` gives the key and params of the line the person reads, and ``brings`` for a
 * value the setting that is there once it is shown. ``mark()`` is another text whenever the view
 * shows something else, and ``keep()`` gives a function that shows again what it shows
 * now. The registry's entry carries ``changed``, the change a creature made last, for its
 * line with Undo.
 *
 * Each message says what can be changed (``windowSaid``), and the marks of that moment
 * are kept here under its number.
 */

import { inject, provide, shallowReactive, watch } from "vue"

const VIEW_OWNER_KEY = "kt:view-owner"
const MOST_MESSAGES = 128
// How long to wait for a part of the page that loads.
const LOADS_MS = 3000

/** This page, until it is loaded again: no other window has the same name. */
export const PAGE = `p_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`

const views = shallowReactive(new Map())
const told = new Map()
let messages = 0

/** Make ``owner`` the chat scope of every view mounted below the calling component. */
export function provideViewOwner(owner) {
  provide(VIEW_OWNER_KEY, owner || null)
}

/** The chat scope views mounted here belong to, or ``null``. */
export function injectViewOwner() {
  return inject(VIEW_OWNER_KEY, null)
}

/** Register a view; returns ``{entry, unregister}``, or ``null`` without an id and owner. */
export function registerView(view) {
  if (!view?.id || !view.owner) return null
  const entry = shallowReactive({ ...view, changed: null })
  views.set(view.id, entry)
  return {
    entry,
    unregister() {
      if (views.get(view.id) === entry) views.delete(view.id)
      entry.changed = null
    },
  }
}

/** The view mounted under ``id`` now, or ``null``. */
export const findView = (id) => views.get(id) || null

/** Every registered view of ``owner``, in registration order. */
export function viewsOf(owner) {
  return owner ? [...views.values()].filter((entry) => entry.owner === owner) : []
}

/** What can be changed for ``owner`` now: name → ``{view, ...setting}``. */
export function settingsOf(owner) {
  const found = {}
  for (const view of viewsOf(owner))
    for (const [name, setting] of Object.entries(view.settings()))
      found[name] = { view, ...setting }
  return found
}

/** The names and values of ``settings``, as a creature is told of them. */
export const canOf = (settings) =>
  Object.fromEntries(Object.entries(settings).map(([name, { values }]) => [name, values]))

/** What a message of ``owner``'s chat says of this window, or ``null`` when nothing can change. */
export function windowSaid(owner) {
  const can = canOf(settingsOf(owner))
  if (!Object.keys(can).length) return null
  const marks = new Map()
  for (const view of viewsOf(owner)) {
    marks.set(view.id, view.mark())
    view.changed = null
  }
  messages += 1
  told.set(messages, { marks, can: JSON.stringify(can) })
  if (told.size > MOST_MESSAGES) told.delete(told.keys().next().value)
  return { page: PAGE, message: messages, can }
}

/** Whether ``view`` shows what it did at ``message``; from here on what it shows now counts. */
export function stoodStill(view, message) {
  const marks = told.get(message)?.marks
  const now = view.mark()
  if (!marks?.has(view.id) || marks.get(view.id) === now) return true
  marks.set(view.id, now)
  return false
}

/** What ``view`` shows now was shown for ``message``. */
export function markShown(view, message) {
  told.get(message)?.marks.set(view.id, view.mark())
}

/** Whether ``can`` is news to who was told of ``message``; from here on it is known. */
export function isNews(can, message) {
  const at = told.get(message)
  const now = JSON.stringify(can)
  if (!at || at.can === now) return false
  at.can = now
  return true
}

/** Return once ``there()`` of the views is true, or after a while. */
export function until(there) {
  if (there()) return Promise.resolve()
  return new Promise((resolve) => {
    const end = () => {
      clearTimeout(timer)
      stop()
      resolve()
    }
    const timer = setTimeout(end, LOADS_MS)
    const stop = watch(there, (is) => is && end())
  })
}

/** Forget every view and message (tests). */
export function resetViews() {
  views.clear()
  told.clear()
}
