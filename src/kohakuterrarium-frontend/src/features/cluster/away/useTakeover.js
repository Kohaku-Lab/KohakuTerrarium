/**
 * Resuming a session on another machine while its own is away: which machines
 * can take it, the one chosen, and the resume itself, which starts at once.
 */

import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** @param {() => string} getSession  @param {() => {nodeId: string}} getMachine */
export function useTakeover(getSession, getMachine) {
  const { t } = useI18n()
  const cluster = useClusterStore()
  const chosen = ref("")
  const busy = ref(false)

  const targets = computed(() =>
    (cluster.connected || []).filter(
      (nodeId) => nodeId !== getMachine().nodeId && !cluster.isSilent(nodeId),
    ),
  )
  const target = computed({
    get: () => (targets.value.includes(chosen.value) ? chosen.value : targets.value[0] || ""),
    set: (nodeId) => (chosen.value = nodeId),
  })

  async function resume() {
    if (busy.value || !target.value) return
    busy.value = true
    try {
      const id = await useTabsStore().createSession({
        kind: "resume",
        sessionName: getSession(),
        attachMode: "chat",
        onNode: target.value,
      })
      if (!id) return
      await Promise.all([
        cluster.refreshAway(),
        useInstancesStore().fetchAll(),
        useConversationsStore().fetchAll({ force: true }),
      ])
    } catch (err) {
      const message = err?.response?.data?.detail || err?.message || String(err)
      ElMessage.error(t("sessions.resumeFailed", { message }))
    } finally {
      busy.value = false
    }
  }

  return { targets, target, busy, resume }
}
