/** What of the legend is on the stage now. */
function present({ nodes, edges }) {
  const names = new Set(['jar'])
  for (const node of nodes.values()) {
    if (!node.goal) continue
    names.add(node.kind === 'creature' ? node.state : node.kind)
    if (node.helpers?.subagents) names.add('axolotl')
    if (node.helpers?.commands) names.add('fish')
  }
  for (const edge of edges.values()) if (edge.kind === 'wire') names.add('wire')
  return names
}

/** Keeps the entries that belong to something on the stage. */
export function showOnly(list, world) {
  const names = present(world)
  for (const entry of list.children) entry.classList.toggle('away', !names.has(entry.dataset.key))
}
