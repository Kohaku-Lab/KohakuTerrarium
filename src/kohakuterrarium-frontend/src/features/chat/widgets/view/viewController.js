/**
 * The ``kt.view`` controller: answers listings and proposals for the chat
 * window that sent the turn's input.
 *
 * ``onViewWidgetOpen`` / ``onViewWidgetClose`` / ``onViewWidgetAck`` are
 * the renderer's hooks. A widget whose ``spec.inputs`` the store did not
 * send is ignored. Each owned widget has one lifecycle record (open →
 * replied → confirmed) until it closes, then a tombstone; only an ``open`` record can
 * reply, and only a send that went out counts as the reply. An applied
 * change is confirmed by an ``accepted`` ack for its reply; without one in
 * ``CONFIRM_GRACE_MS`` it is rolled back (the ``kt.view`` version 1
 * protocol of the view-proposals design, issue #626).
 */

import { watch } from "vue"

import { findView, viewsOwnedBy } from "./views.js"
import { scopeOfStoreId } from "@/platform/scope/useScope"

export const CONFIRM_GRACE_MS = 3000
const MAX_VIEWS = 16
const MAX_TOMBSTONES = 256
const ARG_TYPES = {
  boolean: (v) => typeof v === "boolean",
  string: (v) => typeof v === "string",
  number: (v) => typeof v === "number" && Number.isFinite(v),
  integer: (v) => Number.isInteger(v),
}

const records = new Map()
const tombstones = new Set()
const confirmations = new Map()

function reply(record, name, data) {
  if (record.state !== "open") return false
  if (!record.store.submitWidgetMessage(record.tab, record.id, name, data)) return false
  record.state = "replied"
  return true
}

function creatureOf(store, tab) {
  return typeof store.creatureForTab === "function" ? store.creatureForTab(tab) : tab
}

/** Whether ``entry`` is offered to a widget from ``owner``'s chat tab showing ``creature``. */
function offered(entry, owner, creature) {
  if (!entry || !owner || entry.owner !== owner) return false
  return typeof entry.target !== "function" || entry.target() === creature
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

function propose(record, entry, spec, creature) {
  const answer = (outcome, detail) => reply(record, "result", result(outcome, entry, detail))
  const actions = entry.actions || {}
  const name = typeof spec.action === "string" ? spec.action : ""
  const action = Object.hasOwn(actions, name) ? actions[name] : null
  if (!action) return answer("invalid", `unknown action "${clip(name)}"`)
  const problem = argsProblem(action.args || {}, spec.args)
  if (problem) return answer("invalid", problem)
  if (!Number.isInteger(spec.revision)) return answer("invalid", "revision must be an integer")
  if (spec.revision !== entry.revision()) return answer("stale")
  const change = action.describe(spec.args)
  if (change.from === change.to) return answer("unchanged")

  const pending = {
    widgetId: record.id,
    creature,
    action,
    args: { ...spec.args },
    title: action.title,
    from: change.from,
    to: change.to,
    revision: spec.revision,
    ended: false,
    stopWatch: () => {},
    end(outcome) {
      if (pending.ended) return false
      pending.ended = true
      pending.stopWatch()
      record.pending = null
      if (entry.proposal === pending) entry.proposal = null
      if (!outcome) return false
      return reply(record, "result", result(outcome, outcome === "unavailable" ? null : entry))
    },
  }
  record.pending = pending
  entry.proposal = pending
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
  if (records.has(widget.id) || tombstones.has(widget.id)) return
  const record = { id: widget.id, store, tab, state: "open", pending: null }
  records.set(widget.id, record)
  const owner = scopeOfStoreId(store.$id)
  const creature = creatureOf(store, tab)
  if (spec.op === "list") {
    const views = viewsOwnedBy(owner).filter((entry) => offered(entry, owner, creature))
    reply(record, "views", { views: views.slice(0, MAX_VIEWS).map(describeView) })
    return
  }
  if (spec.op !== "propose") return
  const entry = typeof spec.view === "string" ? findView(spec.view) : null
  if (entry && owner && entry.owner === owner) {
    entry.proposal?.end("cancelled")
    entry.notice = null
  }
  if (!offered(entry, owner, creature)) {
    reply(record, "result", result("unavailable"))
    return
  }
  propose(record, entry, spec, creature)
}

function settle(widgetId, confirmed) {
  const confirmation = confirmations.get(widgetId)
  if (!confirmation) return
  confirmations.delete(widgetId)
  clearTimeout(confirmation.timer)
  const { entry, change } = confirmation
  const current = findView(entry.id) === entry && entry.revision() === change.revision
  if (confirmed) {
    const record = records.get(widgetId)
    if (record) record.state = "confirmed"
    if (current && change.undo) entry.applied = change
    return
  }
  if (!current || !change.rollback) return
  change.rollback()
  entry.notice = "rolledBack"
}

/** ``onClose`` of ``kt.view``: the wait ended, so a pending bar goes away unanswered. */
export function onViewWidgetClose({ widget, reason }) {
  const record = records.get(widget?.id)
  if (!record) return
  records.delete(record.id)
  tombstones.add(record.id)
  if (tombstones.size > MAX_TOMBSTONES) tombstones.delete(tombstones.values().next().value)
  record.pending?.end(null)
  if (reason === "disconnected") settle(record.id, false)
}

/** ``onAck`` of ``kt.view``: an ``accepted`` ack confirms the applied change; others never decide. */
export function onViewWidgetAck({ widget, status, kind }) {
  if (kind === "message" && status === "accepted") settle(widget?.id, true)
}

/** Apply the pending proposal of ``entry``; the change stands once the server accepts the reply. */
export function applyProposal(entry) {
  const pending = entry?.proposal
  if (!pending || pending.ended) return
  if (entry.revision() !== pending.revision) {
    pending.end("stale")
    return
  }
  if (typeof entry.target === "function" && entry.target() !== pending.creature) {
    pending.end("unavailable")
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
  const { action, title, from, to, widgetId } = pending
  const restore = undoArgs ? () => action.apply(undoArgs) : null
  const change = { title, from, to, revision: entry.revision(), undo: restore, rollback: restore }
  entry.applied = null
  confirmations.set(widgetId, {
    entry,
    change,
    timer: setTimeout(() => settle(widgetId, false), CONFIRM_GRACE_MS),
  })
  if (!pending.end("applied")) settle(widgetId, false)
}

export function cancelProposal(entry) {
  entry?.proposal?.end("cancelled")
}

/** Whether ``entry``'s last confirmed change can still be undone. */
export function undoAvailable(entry) {
  const applied = entry?.applied
  return !!applied?.undo && applied.revision === entry.revision()
}

/** Restore the value before the last confirmed apply; local only, nothing is sent. */
export function undoApplied(entry) {
  if (!undoAvailable(entry)) return
  const { undo } = entry.applied
  entry.applied = null
  undo()
}

export function dismissApplied(entry) {
  if (!entry) return
  entry.applied = null
  entry.notice = null
}

/** Lifecycle state of a widget: ``open`` / ``replied`` / ``confirmed`` / ``closed`` / ``""`` (tests). */
export function viewWidgetState(id) {
  return records.get(id)?.state || (tombstones.has(id) ? "closed" : "")
}

/** Forget every record, tombstone and confirmation (tests). */
export function resetViewController() {
  for (const record of [...records.values()]) record.pending?.end(null)
  for (const { timer } of confirmations.values()) clearTimeout(timer)
  records.clear()
  tombstones.clear()
  confirmations.clear()
}
