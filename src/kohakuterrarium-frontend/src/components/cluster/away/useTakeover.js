/**
 * Resuming a session on another machine while its own is away: which machines
 * can take it, the one chosen, and the resume itself, which starts at once.
 */

import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useInstancesStore } from "@/stores/instances"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"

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
