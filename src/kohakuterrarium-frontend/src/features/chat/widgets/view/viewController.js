/**
 * The hooks of the ``kt.view`` renderer: a creature shows something else in this window.
 *
 * Every window of a session gets the widget, and only the page its ``spec.page`` names
 * acts on it, one call after the other. The answer is one message ``view``:
 * ``{outcome, shows, can, other}``, where ``outcome`` is ``changed``, ``same``, ``moved`` (the
 * view shows something else than at the message), ``unknown`` (no such name or value) or
 * ``shown`` (nothing was to be changed), and ``other`` says that the creature was not told
 * of all of ``can``.
 */

import { nextTick } from "vue"

import { PAGE, canOf, findView, isNews, markShown, settingsOf, stoodStill, until } from "./views.js"
import { scopeOfStoreId } from "@/platform/scope/useScope"

// A page that slept hears of a call and of its end in one moment: the end comes first.
const HEARD_MS = 30

const waiting = new Map()
let last = Promise.resolve()

/** ``onOpen`` of ``kt.view``. */
export function onViewWidgetOpen({ widget, store, tab }) {
  const spec = widget?.spec
  if (!widget?.id || spec?.page !== PAGE) return
  const begin = () => {
    waiting.delete(widget.id)
    last = last
      .then(() => answer(spec, store, tab, widget.id))
      .catch((err) => console.error("[kt.view] failed:", err))
  }
  waiting.set(widget.id, setTimeout(begin, HEARD_MS))
}

/** ``onClose`` of ``kt.view``: what was not begun yet does not happen. */
export function onViewWidgetClose({ widget }) {
  clearTimeout(waiting.get(widget?.id))
  waiting.delete(widget?.id)
}

async function answer(spec, store, tab, id) {
  const owner = scopeOfStoreId(store.$id)
  const { outcome, undo } = await act(spec, owner, store.creatureForTab(tab))
  const settings = settingsOf(owner)
  const can = canOf(settings)
  const shows = Object.fromEntries(Object.entries(settings).map(([name, { now }]) => [name, now]))
  const data = { outcome, shows, can, other: isNews(can, spec.message) }
  if (!store.submitWidgetMessage(tab, id, "view", data)) undo?.()
}

async function act({ op, change, to, message }, owner, who) {
  if (op !== "set") return { outcome: "shown" }
  const settings = settingsOf(owner)
  const setting = Object.hasOwn(settings, change) ? settings[change] : null
  if (!setting?.values.includes(to)) return { outcome: "unknown" }
  const { view } = setting
  if (!stoodStill(view, message)) return { outcome: "moved" }
  if (setting.now === to) return { outcome: "same" }
  const before = standing(view)
  const back = before?.back || view.keep()
  setting.set(to)
  await nextTick()
  // Dividing the window mounts the view anew.
  await until(() => findView(view.id))
  const now = findView(view.id) || view
  const close = () => (now.changed = null)
  const undo = () => {
    close()
    back()
  }
  const lines = { ...before?.lines, [change]: { ...setting.said(to), who } }
  now.changed = { lines, back, undo, close, mark: now.mark() }
  markShown(now, message)
  const brings = setting.brings?.[to]
  if (brings) await until(() => Object.hasOwn(settingsOf(owner), brings))
  return { outcome: "changed", undo }
}

/** The change of a creature that ``view`` still shows, or ``null``. */
export function standing(view) {
  return view?.changed && view.changed.mark === view.mark() ? view.changed : null
}

/** Forget what has not begun (tests). */
export function resetViewController() {
  for (const timer of waiting.values()) clearTimeout(timer)
  waiting.clear()
}
