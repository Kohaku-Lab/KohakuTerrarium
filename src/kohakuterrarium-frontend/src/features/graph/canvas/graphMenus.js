/**
 * Context-menu items for every graph target (creature, channel, edge,
 * group, empty canvas). Items depend on the target's live state; the
 * surface dispatches the chosen id.
 */

import { canBecomeTwo } from "@/features/budding/asked"
import { offeredAction } from "@/features/cluster/away/absent"
import { hasLook } from "@/features/looks/choose/asked"

const divider = (id) => ({ id, divider: true })

const startOrStop = (action, t) =>
  action === "start"
    ? { id: "start", label: t("graph.action.start"), icon: "i-carbon-play" }
    : { id: "stop", label: t("graph.action.stop"), icon: "i-carbon-pause" }

const renaming = (t) => ({ id: "rename", label: t("lab.history.rename"), icon: "i-carbon-edit" })

function creatureItems(c, t) {
  const items = [
    { id: "chat", label: t("graph.action.chat"), icon: "i-carbon-chat" },
    { id: "open-tab", label: t("graph.action.openTab"), icon: "i-carbon-launch" },
    { id: "inspect", label: t("graph.action.inspect"), icon: "i-carbon-search-locate" },
    divider("d1"),
  ]
  if (c.status === "busy")
    items.push({
      id: "interrupt",
      label: t("graph.action.interrupt"),
      icon: "i-carbon-stop-outline",
    })
  const action = offeredAction(c)
  if (action) items.push(startOrStop(action, t))
  if (!c.notBack) items.push(renaming(t))
  if (hasLook(c))
    items.push({ id: "look", label: t("looks.change"), icon: "i-carbon-color-palette" })
  if (canBecomeTwo(c)) items.push({ id: "bud", label: t("budding.menu"), icon: "i-carbon-sprout" })
  if (canBecomeTwo(c) && c.budOf)
    items.push({
      id: "give-back",
      label: t("budding.giveBack", { of: c.budOf.name }),
      icon: "i-carbon-reply",
    })
  items.push(
    divider("d2"),
    { id: "new-channel-from", label: t("graph.menu.newChannelFrom"), icon: "i-carbon-flow-stream" },
    { id: "new-creature-wired", label: t("graph.menu.newCreatureWired"), icon: "i-carbon-bot" },
    { id: "focus", label: t("graph.menu.focus"), icon: "i-carbon-center-circle" },
  )
  if (!c.guest && !c.notBack)
    items.push({ id: "make-creature", label: t("shell.leave.creature"), icon: "i-carbon-bee" })
  if (!c.notBack)
    items.push(divider("d3"), {
      id: "remove",
      label: t("graph.action.removeCreature"),
      icon: "i-carbon-trash-can",
      danger: true,
    })
  return items
}

function channelItems(t) {
  return [
    { id: "chat", label: t("graph.menu.openChannel"), icon: "i-carbon-chat" },
    { id: "open-tab", label: t("graph.action.openTab"), icon: "i-carbon-launch" },
    { id: "details", label: t("graph.menu.post"), icon: "i-carbon-send" },
    renaming(t),
    { id: "focus", label: t("graph.menu.focus"), icon: "i-carbon-center-circle" },
    divider("d1"),
    {
      id: "remove",
      label: t("graph.action.removeChannel"),
      icon: "i-carbon-trash-can",
      danger: true,
    },
  ]
}

function edgeItems(e, t) {
  const editable = (e.count || 1) === 1 && (e.kind === "wire" || e.kind === "channel")
  const items = [{ id: "details", label: t("graph.menu.edit"), icon: "i-carbon-edit" }]
  if (editable && e.kind === "wire")
    items.push(
      {
        id: "wire-payload",
        label: e.withContent === false ? t("graph.edge.content") : t("graph.edge.ping"),
        icon: e.withContent === false ? "i-carbon-document" : "i-carbon-notification",
      },
      { id: "wire-reverse", label: t("graph.edge.reverse"), icon: "i-carbon-arrows-horizontal" },
    )
  items.push({
    id: "remove",
    label: t("graph.action.disconnect"),
    icon: "i-carbon-unlink",
    danger: true,
    disabled: !editable,
  })
  return items
}

function sessionItems(t) {
  return [
    { id: "open-tab", label: t("graph.action.openTab"), icon: "i-carbon-launch" },
    { id: "inspect", label: t("graph.action.inspect"), icon: "i-carbon-search-locate" },
    { id: "save-team", label: t("shell.leave.team"), icon: "i-carbon-network-4" },
    divider("session"),
    {
      id: "stop-session",
      label: t("graph.action.stopSession"),
      icon: "i-carbon-power",
      danger: true,
    },
  ]
}

function groupItems(g, t) {
  const items = [
    { id: "details", label: t("graph.dock.details"), icon: "i-carbon-information" },
    {
      id: "toggle-collapse",
      label: g.collapsed ? t("graph.group.expand") : t("graph.group.collapse"),
      icon: g.collapsed ? "i-carbon-expand-categories" : "i-carbon-collapse-categories",
    },
  ]
  if (g.kind === "session") {
    items.push(
      { id: "focus-session", label: t("graph.action.focusSession"), icon: "i-carbon-zoom-in-area" },
      ...sessionItems(t),
    )
  }
  return items
}

function paneItems(session, view, t) {
  const disabled = view.isSample || !view.model.sessions.length
  return [
    { id: "add-creature", label: t("graph.action.addCreature"), icon: "i-carbon-bot", disabled },
    {
      id: "add-channel",
      label: t("graph.action.addChannel"),
      icon: "i-carbon-flow-stream",
      disabled,
    },
    { id: "invite", label: t("guests.title"), icon: "i-carbon-partnership" },
    divider("d1"),
    { id: "fit", label: t("graph.toolbar.fit"), icon: "i-carbon-fit-to-screen" },
    { id: "relayout", label: t("graph.toolbar.relayout"), icon: "i-carbon-renew" },
    ...(session && !view.isSample ? [divider("d2"), ...sessionItems(t)] : []),
  ]
}

/**
 * Items for `target` = {kind, item}; returns [] for unknown targets. The item
 * of the empty canvas (`pane`) is the session it shows, when it shows one.
 */
export function menuItemsFor(target, view, t) {
  switch (target?.kind) {
    case "creature":
      return creatureItems(target.item, t)
    case "channel":
      return channelItems(t)
    case "edge":
      return edgeItems(target.item, t)
    case "group":
      return groupItems(target.item, t)
    case "pane":
      return paneItems(target.item, view, t)
    default:
      return []
  }
}
