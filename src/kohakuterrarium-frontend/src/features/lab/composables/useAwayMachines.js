/**
 * The machines that are away, for the lab: `[{nodeId, since, sessions}]`,
 * each session with its name; one that no list names is called as its recent row.
 */

import { computed } from "vue"

import { useClusterStore } from "@/state/machines/cluster"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { useTabsStore } from "@/state/tabs/tabs"

export function useAwayMachines(recentRows) {
  const cluster = useClusterStore()
  const { nameOf } = useSessionNames()
  const tabs = useTabsStore()

  const machines = computed(() => {
    const recent = new Map(recentRows.value.map((row) => [row.key, row.label]))
    return cluster.away.map((machine) => ({
      ...machine,
      sessions: machine.sessions.map((id) => ({
        id,
        stopping: machine.stopping?.[id] || "",
        name: nameOf(id, { given: [recent.get(id)] }) || id,
      })),
    }))
  })

  function openSession(session) {
    void tabs.openSurface(session.id, "chat", { config_name: session.name })
  }

  return { machines, openSession }
}
