import { loadChatStores } from "@/features/chat/store/chatStores"
import { useInstancesStore } from "@/features/shell/store/instances"
import { matchesInstance } from "@/features/shell/store/matchesInstance"
import { useSessionNames } from "@/features/shell/store/useSessionNames"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** Show the session ``scope`` in its own tab, opening the tab when it is not open. */
export function openSessionScope(scope) {
  if (!scope) return false
  const tabs = useTabsStore()
  const id = `attach:${scope}`
  void tabs.openSurface(scope, "chat")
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
  void loadChatStores().then((useChatStore) => useChatStore(scope).openTab(tab))
  return true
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
  const inst = instances.list.find((it) => matchesInstance(it, scope)) || null
  // Detached/editor windows bind the DEFAULT chat store (scope "default"),
  // which is a routing placeholder, not an instance identity — showing it
  // verbatim would leak "default · …" into localized bodies.
  const sessionName =
    (inst && useSessionNames().nameOf(inst.id || inst.graph_id)) ||
    (scope && scope !== "default" ? scope : "")
  const creatureName = whoAsks({ scope, tab })
  if (!creatureName) return sessionName
  // A session of one creature often has its name.
  if (creatureName === sessionName) return creatureName
  return sessionName ? `${sessionName} · ${creatureName}` : creatureName
}

/** The name of the creature whose conversation `tab` is. */
export function whoAsks({ scope, tab }) {
  const inst = useInstancesStore().list.find((it) => matchesInstance(it, scope))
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
  return useSessionNames().creatureIn(scope, creature?.name || tab || "")
}
