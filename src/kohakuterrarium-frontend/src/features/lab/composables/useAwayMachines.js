/**
 * The machines that are away, for the lab: `[{nodeId, since, sessions}]`,
 * each session with the name people know it by. Names come from the recent
 * rows, else from the open conversations.
 */

import { computed } from "vue"

import { recentHeadline } from "@/features/lab/model/recentRow"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

export function useAwayMachines(recentRows) {
  const cluster = useClusterStore()
  const conversations = useConversationsStore()
  const tabs = useTabsStore()

  const machines = computed(() => {
    const recent = new Map(recentRows.value.map((row) => [row.key, recentHeadline(row)]))
    const open = new Map(conversations.rows.map((row) => [row.saved_name, row]))
    return cluster.away.map((machine) => ({
      ...machine,
      sessions: machine.sessions.map((id) => ({
        id,
        stopping: machine.stopping?.[id] || "",
        name: recent.get(id) || open.get(id)?.title || open.get(id)?.config_name || id,
      })),
    }))
  })

  function openSession(session) {
    void tabs.openSurface(session.id, "chat", { config_name: session.name })
  }

  return { machines, openSession }
}
