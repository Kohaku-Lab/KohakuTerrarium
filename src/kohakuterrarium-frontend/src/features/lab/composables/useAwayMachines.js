/**
 * The machines that are away, for the lab: `[{nodeId, since, sessions}]`,
 * each session with its name; one that no list names is called as its recent row.
 */

import { computed } from "vue"

import { recentHeadline } from "@/features/lab/model/recentRow"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useSessionNames } from "@/features/shell/store/useSessionNames"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

export function useAwayMachines(recentRows) {
  const cluster = useClusterStore()
  const { nameOf } = useSessionNames()
  const tabs = useTabsStore()

  const machines = computed(() => {
    const recent = new Map(recentRows.value.map((row) => [row.key, recentHeadline(row)]))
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
