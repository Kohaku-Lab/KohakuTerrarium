/**
 * The ``kt.view`` controller: answers listings and proposals for the chat
 * window that sent the turn's input.
 *
 * ``onViewWidgetOpen`` / ``onViewWidgetClose`` are the renderer's
 * ``onOpen`` / ``onClose`` hooks. A widget whose ``spec.inputs`` the store
 * did not send is ignored. Every widget gets at most one reply: ``views``
 * for a listing, ``result`` for a proposal (the ``kt.view`` version 1
 * protocol of the view-proposals design, issue #626).
 */

import { reactive, watch } from "vue"

import { findView, viewsOwnedBy } from "./views.js"
import { scopeOfStoreId } from "@/composables/useScope"

const MAX_VIEWS = 16
const MAX_REMEMBERED = 64
const ARG_TYPES = {
  boolean: (v) => typeof v === "boolean",
  string: (v) => typeof v === "string",
  number: (v) => typeof v === "number" && Number.isFinite(v),
  integer: (v) => Number.isInteger(v),
}

const answered = new Set()
const pendingByWidget = new Map()
const claimed = reactive(new Map())

function remember(collection, key, value) {
  if (collection instanceof Set) collection.add(key)
  else collection.set(key, value)
  if (collection.size > MAX_REMEMBERED) collection.delete(collection.keys().next().value)
}

function replier(store, tab, widgetId) {
  return (name, data) => {
    if (answered.has(widgetId)) return
    remember(answered, widgetId)
    store.submitWidgetMessage(tab, widgetId, name, data)
  }
}

function describeView(entry) {
  return {
    id: entry.id,
    kind: entry.kind,
    title: entry.title,
    revision: entry.revision(),
    state: entry.state(),
    actions: Object.entries(entry.actions || {}).map(([name, action]) => ({
      name,
      title: action.title,
      args: { ...action.args },
    })),
  }
}

function result(outcome, entry, detail = "") {
  const data = { outcome }
  if (entry) {
    data.state = entry.state()
    data.revision = entry.revision()
  }
  if (detail) data.detail = detail
  return data
}

function clip(value) {
  return String(value).slice(0, 64)
}

/** Why ``args`` does not fit the action's declared arguments, or "" when it does. */
function argsProblem(declared, args) {
  if (!args || typeof args !== "object" || Array.isArray(args)) return "args must be an object"
  for (const key of Object.keys(args))
    if (!Object.hasOwn(declared, key)) return `unexpected argument "${clip(key)}"`
  for (const [key, type] of Object.entries(declared))
    if (!ARG_TYPES[type]?.(args[key])) return `argument "${key}" must be a ${type}`
  return ""
}

function propose(entry, spec, reply, widgetId) {
  const actions = entry.actions || {}
  const name = typeof spec.action === "string" ? spec.action : ""
  const action = Object.hasOwn(actions, name) ? actions[name] : null
  if (!action) return reply("result", result("invalid", entry, `unknown action "${clip(name)}"`))
  const problem = argsProblem(action.args || {}, spec.args)
  if (problem) return reply("result", result("invalid", entry, problem))
  if (!Number.isInteger(spec.revision))
    return reply("result", result("invalid", entry, "revision must be an integer"))
  if (spec.revision !== entry.revision()) return reply("result", result("stale", entry))
  const change = action.describe(spec.args)
  if (change.from === change.to) return reply("result", result("unchanged", entry))

  entry.proposal?.end("cancelled")
  entry.applied = null
  const pending = {
    widgetId,
    action,
    args: { ...spec.args },
    title: action.title,
    from: change.from,
    to: change.to,
    revision: spec.revision,
    ended: false,
    stopWatch: () => {},
    end(outcome) {
      if (pending.ended) return
      pending.ended = true
      pending.stopWatch()
      pendingByWidget.delete(widgetId)
      if (entry.proposal === pending) entry.proposal = null
      if (outcome) reply("result", result(outcome, outcome === "unavailable" ? null : entry))
    },
  }
  entry.proposal = pending
  pendingByWidget.set(widgetId, pending)
  pending.stopWatch = watch(
    () => entry.revision(),
    (revision) => {
      if (revision !== pending.revision) pending.end("stale")
    },
    { flush: "sync" },
  )
}

/** ``onOpen`` of ``kt.view``. */
export function onViewWidgetOpen({ widget, store, tab }) {
  const spec = widget?.spec
  if (!widget?.id || !spec || typeof spec !== "object") return
  if (!store?.ownsInput?.(spec.inputs)) return
  if (answered.has(widget.id) || pendingByWidget.has(widget.id)) return
  const owner = scopeOfStoreId(store.$id)
  const reply = replier(store, tab, widget.id)
  if (spec.op === "list") {
    reply("views", { views: viewsOwnedBy(owner).slice(0, MAX_VIEWS).map(describeView) })
    return
  }
  if (spec.op !== "propose") return
  const entry = typeof spec.view === "string" ? findView(spec.view) : null
  remember(claimed, widget.id, { title: entry?.owner === owner ? entry.title : "" })
  if (!entry || !owner || entry.owner !== owner) {
    reply("result", result("unavailable"))
    return
  }
  propose(entry, spec, reply, widget.id)
}

/** ``onClose`` of ``kt.view``: the wait ended, so the bar goes away unanswered. */
export function onViewWidgetClose({ widget }) {
  pendingByWidget.get(widget?.id)?.end(null)
}

/** Apply the pending proposal of ``entry`` and tell the creature what the view now shows. */
export function applyProposal(entry) {
  const pending = entry?.proposal
  if (!pending || pending.ended) return
  if (entry.revision() !== pending.revision) {
    pending.end("stale")
    return
  }
  pending.stopWatch()
  let undoArgs = null
  try {
    undoArgs = pending.action.apply(pending.args)
  } catch (err) {
    console.error("[kt.view] apply failed:", err)
    pending.end("unavailable")
    return
  }
  pending.end("applied")
  const { action, title, from, to } = pending
  entry.applied = {
    title,
    from,
    to,
    revision: entry.revision(),
    undo: undoArgs ? () => action.apply(undoArgs) : null,
  }
}

export function cancelProposal(entry) {
  entry?.proposal?.end("cancelled")
}

/** Whether ``entry``'s last applied change can still be undone. */
export function undoAvailable(entry) {
  const applied = entry?.applied
  return !!applied?.undo && applied.revision === entry.revision()
}

/** Restore the value before the last apply; local only, nothing is sent. */
export function undoApplied(entry) {
  if (!undoAvailable(entry)) return
  const { undo } = entry.applied
  entry.applied = null
  undo()
}

export function dismissApplied(entry) {
  if (entry) entry.applied = null
}

/** Whether this window claimed ``widget`` as one of its own proposals. */
export function isOwnedProposal(widget) {
  return widget?.spec?.op === "propose" && claimed.has(widget.id)
}

/** Title of the view an owned proposal targets ("" when it was not found). */
export function proposalTitle(widget) {
  return claimed.get(widget?.id)?.title || ""
}

/** Forget every answered, pending and claimed widget (tests). */
export function resetViewController() {
  for (const pending of [...pendingByWidget.values()]) pending.end(null)
  answered.clear()
  claimed.clear()
}
