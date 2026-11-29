/**
 * Adjustable views a creature may propose changes to (``kt.view``).
 *
 * A mounted view registers ``{id, kind, owner, title, state(), revision(),
 * actions}``; ``owner`` is the chat scope the view belongs to, and a view
 * with no owner is never registered. An action is ``{title, args,
 * describe(args) -> {from, to}, apply(args) -> undoArgs | null}``, and
 * ``revision()`` already reflects a change when ``apply`` returns. The
 * registry entry also carries the pending ``proposal`` and the last
 * ``applied`` change, which the view's proposal bar draws. Internal for now.
 */

import { inject, provide, shallowReactive } from "vue"

export const VIEW_OWNER_KEY = "kt:view-owner"

const views = shallowReactive(new Map())

/** Make ``owner`` the chat scope of every view mounted below the calling component. */
export function provideViewOwner(owner) {
  provide(VIEW_OWNER_KEY, owner || null)
}

/** The chat scope views mounted here belong to, or ``null``. */
export function injectViewOwner() {
  return inject(VIEW_OWNER_KEY, null)
}

function retire(entry) {
  entry.applied = null
  entry.proposal?.end("unavailable")
}

/** Register a view; returns ``{entry, unregister}``, or ``null`` without an id and owner. */
export function registerView(view) {
  if (!view || typeof view.id !== "string" || !view.id || !view.owner) return null
  const entry = shallowReactive({ ...view, proposal: null, applied: null })
  const previous = views.get(view.id)
  views.set(view.id, entry)
  if (previous) retire(previous)
  return {
    entry,
    unregister() {
      if (views.get(view.id) === entry) views.delete(view.id)
      retire(entry)
    },
  }
}

export function findView(id) {
  return views.get(id) || null
}

/** Every registered view whose owner is ``owner``, in registration order. */
export function viewsOwnedBy(owner) {
  if (!owner) return []
  return [...views.values()].filter((entry) => entry.owner === owner)
}

/** Forget every view (tests). */
export function resetViews() {
  views.clear()
}
