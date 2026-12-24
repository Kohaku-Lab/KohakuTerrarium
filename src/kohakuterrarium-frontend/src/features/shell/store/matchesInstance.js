/** Whether `id` names `instance`, by its own id or by one of its creatures. */
export function matchesInstance(instance, id) {
  if (!instance || !id) return false
  if ([instance.id, instance.graph_id, instance.session_id].includes(id)) return true
  return (instance.creatures || []).some(
    (one) => one.creature_id === id || one.agent_id === id || one.name === id,
  )
}
