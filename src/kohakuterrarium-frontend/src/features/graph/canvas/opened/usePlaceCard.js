/**
 * The card on the canvas for what has no node to open: a line, a group of
 * nodes, a channel the view does not draw, or a question about the session. It closes when its subject is gone
 * or something else is selected; a wire that was changed is a new wire between
 * the same two and keeps its card.
 */

import { onScopeDispose, shallowRef, watch } from "vue"

// A changed wire is away for a moment, until the snapshot with the new one is here.
const GONE_MS = 1200

const isWireBetween = (e, a, b) =>
  e.kind === "wire" && ((e.source === a && e.target === b) || (e.source === b && e.target === a))

/** `lines()`: the edges of the drawing, those a view builds itself included. */
export function usePlaceCard(view, lines = () => view.projection.edges) {
  // {at: canvas point, id: line, group or channel | null, request: question | null}
  const card = shallowRef(null)
  // The subject as last seen: {kind, id, item}.
  const subject = shallowRef(null)
  let gone = null

  function find() {
    if (!card.value?.id) return null
    const edges = lines()
    const { id } = card.value
    const group = view.projection.groups.find((g) => g.id === id)
    if (group) return { kind: "group", id, item: group }
    const entry = view.index.get(id)
    if (entry?.kind === "channel") return { kind: "channel", id, item: entry.item }
    let edge = edges.find((e) => e.id === id) || (entry?.kind === "edge" ? entry.item : null)
    const was = edge ? null : subject.value?.item
    if (was?.kind === "wire") edge = edges.find((e) => isWireBetween(e, was.source, was.target))
    return edge ? { kind: "edge", id: edge.id, item: view.index.get(edge.id)?.item || edge } : null
  }

  watch([() => view.projection, () => view.index], () => {
    if (!card.value?.id) return
    clearTimeout(gone)
    const now = find()
    if (!now) {
      gone = setTimeout(close, GONE_MS)
      return
    }
    subject.value = now
    if (now.id === card.value.id) return
    card.value = { ...card.value, id: now.id }
    view.select(now.kind, now.id, now.item)
  })

  watch(
    () => view.selection?.id,
    (id) => {
      if (card.value?.id && id !== card.value.id) close()
    },
  )

  /** Show the card of the line or group `id` at `at`; without `id` only the question `request`. */
  function show(at, { id = null, request = null } = {}) {
    clearTimeout(gone)
    card.value = { at, id, request }
    subject.value = find()
  }

  function close() {
    clearTimeout(gone)
    card.value = null
    subject.value = null
  }

  /** Put the question `request` on the card, or take it away. */
  function ask(request) {
    if (!request && !card.value?.id) return close()
    if (card.value) card.value = { ...card.value, request }
  }

  onScopeDispose(() => clearTimeout(gone))
  return { card, subject, show, close, ask }
}
