/**
 * Visual roles for the graph view, drawn only from the gem palette:
 * channel = aquamarine, direct creature → creature reach = sage,
 * output wire = sapphire, sub-agent = taaffeite, focus/selection and the
 * control plane (privileged nodes, their channel links) = iolite, status per
 * StatusDot semantics, lineage = warm.
 */

import { GEM } from "@/design/format/colors"
import { machineName } from "@/features/cluster/machineName"
import { HOST_SITE } from "@/features/cluster/hosts"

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
