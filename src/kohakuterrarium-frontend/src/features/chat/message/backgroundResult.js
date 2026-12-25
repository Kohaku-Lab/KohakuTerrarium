/** Shape a `background_result` frame into the delivery banner's row fields. */

// A run of a sub-agent is named `agent_<sub-agent>[<id>]`.
const LABEL = /^(?:agent_)?([^[\]\r\n]+)\[[0-9a-fA-F]{6}\]$/

/** Most groups a collapsed banner names before folding the rest. */
export const MAX_BANNER_GROUPS = 4

/** The tool or sub-agent of a label such as `read[fbce44]`. */
export function deliveredName(label) {
  const match = LABEL.exec(label)
  return match ? match[1] : label
}

/** Every delivered label; a frame without `labels` carries them joined in `label`. */
export function deliveryLabels(data) {
  if (Array.isArray(data.labels) && data.labels.length) return data.labels.map(String)
  const label = data.label || data.job_id || ""
  return label ? String(label).split(", ") : []
}

/** `[{ name, count }]` by tool name, most frequent first, ties in arrival order. */
export function deliveryGroups(labels) {
  const counts = new Map()
  for (const label of labels) {
    const name = deliveredName(label)
    counts.set(name, (counts.get(name) || 0) + 1)
  }
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count)
}

export function backgroundResultFields(data) {
  const labels = deliveryLabels(data)
  return {
    label: labels.join(", "),
    labels,
    groups: deliveryGroups(labels),
    kind: data.kind || "tool",
    jobId: data.job_id || "",
  }
}

/** One label as itself, several as `read ×5 · bash ×1`. */
export function deliverySummary(message) {
  const labels = deliveryLabels(message)
  if (labels.length <= 1) return labels[0] || "background"
  return deliveryGroups(labels)
    .map((group) => `${group.name} ×${group.count}`)
    .join(" · ")
}
