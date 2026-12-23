import { useChatStore } from "@/features/chat/store/chat"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** Show the session ``scope`` in its own tab, opening the tab when it is not open. */
export function openSessionScope(scope) {
  if (!scope) return false
  const tabs = useTabsStore()
  const id = `attach:${scope}`
  tabs.openTab({ kind: "attach", id, target: scope })
  tabs.activateTab(id)
  return true
}

/** Show the session ``scope`` in tab group ``groupId`` at ``index`` (-1 appends), activating it. */
export function openSessionScopeAt(scope, groupId, index = -1) {
  if (!scope) return false
  useTabsStore().placeTab({ kind: "attach", id: `attach:${scope}`, target: scope }, groupId, index)
  return true
}

export function navigateToAttention({ scope, tab }) {
  if (!scope || !tab) return false
  openSessionScope(scope)
  useChatStore(scope).openTab(tab)
  return true
}

function _matchesInstance(inst, id) {
  if (!inst || !id) return false
  if (inst.id === id || inst.graph_id === id || inst.session_id === id) return true
  return (inst.creatures || []).some(
    (c) => c.creature_id === id || c.agent_id === id || c.name === id,
  )
}

/**
 * Resolve a human-readable attention target for notification bodies.
 *
 * ``scope`` is the attach scope (session/graph id) and ``tab`` the creature
 * source name. Falls back to ``tab`` for the creature label (the listing
 * poll may momentarily lack creature detail) and to the raw identifiers
 * when the session is no longer listed (e.g. stopped between the edge and
 * the notification).
 */
export function attentionTargetLabel({ scope, tab }) {
  const instances = useInstancesStore()
  const inst = instances.list.find((it) => _matchesInstance(it, scope)) || null
  // Detached/editor windows bind the DEFAULT chat store (scope "default"),
  // which is a routing placeholder, not an instance identity — showing it
  // verbatim would leak "default · …" into localized bodies.
  const sessionName =
    (inst && (inst.session_name || inst.config_name)) || (scope && scope !== "default" ? scope : "")
  const creatures = inst?.creatures || []
  // ``_tabForSource`` rewrites the privileged creature's real WS source
  // name to the tab key "root"; resolve that alias through is_root so the
  // label shows the creature's actual name.
  const isRootAlias = tab === "root" && creatures.some((c) => c.is_root && c.name)
  const creature = creatures.find((c) =>
    isRootAlias ? c.is_root : c.name === tab || c.creature_id === tab,
  )
  // The periodic listActive() poll replaces list entries with listing
  // shapes whose ``creatures`` normalizes to [] — a known creature can be
  // missing from the record at any moment. The edge's ``tab`` IS the
  // creature's WS source name, so it is a safe label fallback.
  const creatureName = creature?.name || tab || ""
  if (!creatureName) return sessionName
  // A session of one creature often has its name.
  if (creatureName === sessionName) return creatureName
  return sessionName ? `${sessionName} · ${creatureName}` : creatureName
}
