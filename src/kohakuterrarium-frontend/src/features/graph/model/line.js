/** What a line of the graph says of itself: who gives whom what, through what. Pure. */

import { nameList } from "@/platform/i18n/nameList"

function channelWords(edge, { nameOf, itemOf, t }) {
  const name = nameOf(edge.source)
  const channel = itemOf(edge.target)
  const names = (ids) => nameList(ids.filter((id) => id !== edge.source).map(nameOf))
  const words = [t(`graph.line.${edge.mode}`, { name, channel: edge.channelName })]
  if (channel && edge.mode !== "listen") {
    const hearing = names(channel.listeners)
    words.push(hearing ? t("graph.line.heardBy", { names: hearing }) : t("graph.line.unheard"))
  }
  if (channel && edge.mode !== "send") {
    const speaking = names(channel.senders)
    words.push(speaking ? t("graph.line.saidBy", { names: speaking }) : t("graph.line.silent"))
  }
  if (edge.control) words.push(t("graph.line.privileged", { name }))
  return words
}

/**
 * The words of `edge` (a projection edge), the first line being the main one.
 * `nameOf(id)`: name of a node; `itemOf(id)`: its item in the model, if any.
 */
export function lineWords(edge, { nameOf, itemOf, t }) {
  const ends = { source: nameOf(edge.source), target: nameOf(edge.target) }
  // An arrow a view draws for several channels, or for wires alone.
  if (edge.kind === "channel" && edge.members)
    return edge.labels.length
      ? [t("graph.line.via", { ...ends, channels: nameList(edge.labels) })]
      : [t("graph.line.ping", ends)]
  if (edge.count > 1) return [t("graph.line.bundle", { ...ends, n: edge.count })]
  switch (edge.kind) {
    case "channel":
      return itemOf(edge.target)
        ? channelWords(edge, { nameOf, itemOf, t })
        : [t(`graph.line.${edge.mode}`, { name: ends.source, channel: edge.channelName })]
    case "wire": {
      const words = [t(edge.withContent === false ? "graph.line.ping" : "graph.line.wire", ends)]
      if (edge.prompt) words.push(t("graph.line.prompt"))
      return words
    }
    case "via":
      return [t("graph.line.via", { ...ends, channels: nameList(edge.labels || []) })]
    case "lineage":
      return [t(edge.bud ? "graph.line.bud" : "graph.line.lineage", ends)]
    case "authority":
      return [t("graph.line.lineage", ends)]
    default:
      return [t(`graph.line.${edge.kind}`, ends)]
  }
}
