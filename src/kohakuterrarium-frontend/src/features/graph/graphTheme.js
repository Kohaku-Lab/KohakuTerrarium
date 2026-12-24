/**
 * Visual roles for the graph view, drawn only from the gem palette:
 * channel = aquamarine, direct creature → creature reach = sage,
 * output wire = sapphire, sub-agent = taaffeite, focus/selection and the
 * control plane (privileged nodes, their channel links) = iolite, status per
 * StatusDot semantics, lineage = warm.
 */

import { GEM } from "@/design/format/colors"
import { machineName } from "@/features/cluster/machineName"
import { HOST_SITE, asksUser } from "@/features/graph/model/data/model"

export { asksUser }

export const EDGE_COLOR = Object.freeze({
  channel: GEM.aquamarine.main,
  via: GEM.aquamarine.main,
  direct: GEM.sage.main,
  wire: "var(--kg-mark-sapphire)",
  lineage: "#A09A92",
  authority: "#8A8480",
  control: "var(--kg-mark-iolite)",
  focus: "var(--kg-mark-iolite)",
})

export const STATUS_STYLE = Object.freeze({
  busy: { glyph: "●", text: "text-aquamarine", ring: "ring-aquamarine/50", dot: "bg-aquamarine" },
  idle: { glyph: "○", text: "text-amber", ring: "ring-amber/30", dot: "bg-amber" },
  paused: { glyph: "‖", text: "text-amber", ring: "ring-amber/40", dot: "bg-amber" },
  stopped: { glyph: "■", text: "text-warm-400", ring: "ring-warm-400/30", dot: "bg-warm-400" },
  away: { glyph: "–", text: "text-warm-400", ring: "ring-warm-400/30", dot: "bg-warm-400" },
  asks: {
    glyph: "?",
    text: "text-amber-shadow dark:text-amber-light font-medium",
    ring: "ring-amber/50",
    dot: "bg-amber ring-2 ring-amber/45",
  },
  outage: { glyph: "◷", text: "text-amber", ring: "ring-amber/40", dot: "bg-amber" },
  error: { glyph: "!", text: "text-coral", ring: "ring-coral/50", dot: "bg-coral" },
})

export function statusStyle(status) {
  return STATUS_STYLE[status] || STATUS_STYLE.idle
}

/** What the sign of a creature shows: that it asks the user something, or that its service does not answer, goes before working and idle. */
export function shownStatus(creature) {
  const { outage, status } = creature
  if (asksUser(creature)) return "asks"
  return outage && (status === "busy" || status === "idle") ? "outage" : status
}

/** The frame of the card of a creature that waits for the user. */
export const ASKS_FRAME = "border-amber ring-2 ring-amber/40"

const STATUS_KEY = Object.freeze({ asks: "touch.ask.waits", outage: "outage.state" })

/** The words of a shown status. */
export const statusKey = (status) => STATUS_KEY[status] || `graph.status.${status}`

const GROUP_ICON = Object.freeze({
  host: "i-carbon-bare-metal-server",
  control: "i-carbon-security",
  session: "i-carbon-network-4",
})

const GROUP_TITLE_KEY = Object.freeze({
  control: "graph.group.privileged",
})

export function groupIcon(kind) {
  return GROUP_ICON[kind] || GROUP_ICON.session
}

/** Display title of a group; a privileged-node group carries its session name only when several are shown. */
export function groupTitle(group, t) {
  if (group.key === HOST_SITE) return machineName(group.key, t)
  const key = GROUP_TITLE_KEY[group.kind]
  if (!key) return group.label
  return group.label ? `${t(key)} · ${group.label}` : t(key)
}

/** Zoom → level of detail used by node components. */
export function lodForZoom(zoom) {
  if (zoom < 0.45) return "far"
  if (zoom < 0.8) return "mid"
  return "near"
}
