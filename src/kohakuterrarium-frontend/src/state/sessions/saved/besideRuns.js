import { CLOCK, dateText } from "@/platform/time/dateText"

/**
 * The records of agents that plugins ran beside the creatures of a session, from its tree
 * payload, oldest first: `{id, host, label}`. `id` is what the events are asked for by.
 */
export function besideRuns(tree) {
  return (tree?.nodes || [])
    .filter((node) => node.type === "attached" && node.plugin)
    .sort((a, b) => (a.started_at || 0) - (b.started_at || 0))
    .map((node) => ({ id: node.id, host: node.host, label: runLabel(node) }))
}

function runLabel({ plugin, role, started_at: began }) {
  const when =
    began && dateText(new Date(began * 1000), { month: "short", day: "numeric", ...CLOCK })
  return [plugin, role, when].filter(Boolean).join(" · ")
}
