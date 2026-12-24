/**
 * Build the confirmation shown before a destructive graph action, with the
 * consequences computed from the current topology. Edges need no confirm, nor does
 * stopping a session in which nobody works: those run at once.
 *
 * A request is `{ title, lines, confirmLabel, run }`. One with `choices`, each
 * `{ id, label, lines, run }`, has no `run` of its own; the first is preselected.
 */

import {
  childrenOf,
  descendantsOf,
  predictChannelRemoval,
  predictRemoval,
} from "@/features/graph/model/data/model"

function splitLines(t, components) {
  if (components.length <= 1) return []
  return [
    t("graph.confirm.splits", { n: components.length }),
    ...components.map(
      (names) =>
        `· ${names.slice(0, 6).join(", ")}${names.length > 6 ? ` +${names.length - 6}` : ""}`,
    ),
  ]
}

/** That those of `creatures` whose machine is away are removed there later. */
function laterLines(t, creatures) {
  const away = creatures.filter((c) => c.status === "away")
  return [...new Set(away.map((c) => c.hostId))].map((machine) => {
    const names = away.filter((c) => c.hostId === machine).map((c) => c.name)
    return t("machine.removedLater", { names: names.join(", "), machine })
  })
}

/** What may happen to the creatures below one that is removed; empty when there are none. */
export function removalChoices(model, actions, t, creature) {
  const there = (one) => !one.notBack
  const children = childrenOf(model, creature.id).filter(there)
  if (!children.length) return []
  const below = descendantsOf(model, creature.id).filter(there)
  const heir = model.creatures.find((c) => c.id === creature.parentId)
  return [
    {
      id: "keep",
      label: heir
        ? t("graph.team.keepFor", { n: children.length, name: heir.name })
        : t("graph.team.keep", { n: children.length }),
      lines: splitLines(t, predictRemoval(model, creature.id)),
      run: () => actions.removeCreature(creature),
    },
    {
      id: "subtree",
      label: t("graph.team.removeAll", { n: below.length }),
      lines: [
        `· ${below.map((c) => c.name).join(", ")}`,
        ...laterLines(t, below),
        ...splitLines(t, predictRemoval(model, creature.id, { subtree: true })),
      ],
      run: () => actions.removeCreature(creature, { subtree: true }),
    },
  ]
}

export function creatureDeleteRequest(view, actions, t, creature) {
  const lines = [
    t(creature.guest ? "guests.confirmBody" : "graph.confirm.removeCreatureBody", {
      name: creature.name,
    }),
  ]
  if (creature.status === "busy") lines.push(t("graph.confirm.interruptsTurn"))
  if (creature.privileged) lines.push(t("graph.confirm.privileged"))
  lines.push(...laterLines(t, [creature]))
  const request = {
    title: t("graph.confirm.removeCreature", { name: creature.name }),
    lines,
    confirmLabel: t("graph.action.remove"),
  }
  const choices = removalChoices(view.model, actions, t, creature)
  if (choices.length) return { ...request, choices }
  lines.push(...splitLines(t, predictRemoval(view.model, creature.id)))
  return { ...request, run: () => actions.removeCreature(creature) }
}

export function channelDeleteRequest(view, actions, t, channel) {
  const members = new Set([...channel.senders, ...channel.listeners]).size
  const lines = [t("graph.confirm.removeChannelBody", { name: channel.name, n: members })]
  lines.push(...splitLines(t, predictChannelRemoval(view.model, channel.id)))
  return {
    title: t("graph.confirm.removeChannel", { name: channel.name }),
    lines,
    confirmLabel: t("graph.action.remove"),
    run: () => actions.removeChannel(channel),
  }
}

/** Request to stop a session, or null when no creature works in it: then it is stopped now. */
export function sessionStopRequest(view, actions, t, session) {
  const works = (c) => c.sessionId === session.id && c.status === "busy"
  if (!view.model.creatures.some(works)) {
    actions.stopSession(session.id)
    return null
  }
  return {
    title: t("graph.confirm.stopSession", { name: session.name }),
    lines: [t("graph.confirm.stopSessionBody", { n: session.creatureIds.length })],
    confirmLabel: t("graph.action.stopSession"),
    run: () => actions.stopSession(session.id),
  }
}

/** Request for the current selection, or null when nothing needs confirming. */
export function deleteRequestForSelection(view, actions, t) {
  const sel = view.selected
  if (!sel) return null
  if (sel.kind === "creature") return creatureDeleteRequest(view, actions, t, sel.item)
  if (sel.kind === "channel") return channelDeleteRequest(view, actions, t, sel.item)
  if (sel.kind === "edge") {
    if (sel.item.kind === "wire" || sel.item.kind === "channel") actions.removeEdge(sel.item)
    return null
  }
  if (sel.kind === "group" && sel.item.kind === "session") {
    const session = view.model.sessions.find((s) => s.id === sel.item.key)
    return session ? sessionStopRequest(view, actions, t, session) : null
  }
  return null
}
