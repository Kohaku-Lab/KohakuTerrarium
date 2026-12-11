<template>
  <div :data-test="`project-session-${session.name}`" :draggable="!editingName" @click.self="open">
    <button type="button" class="w-full flex items-center gap-2 pl-3 pr-3 py-1 text-left hover:bg-warm-300/50 dark:hover:bg-warm-700/50 disabled:cursor-wait" :class="busy ? 'opacity-70' : ''" :disabled="busy" :title="row.label" @click="open">
      <span class="w-1.5 h-1.5 rounded-full shrink-0 bg-warm-400" />
      <InlineName defer-click @activate="open" class="flex-1 min-w-0 truncate text-[12px] text-warm-700 dark:text-warm-300" :value="row.label" :rename="sessionTitle.rename" @editing="editingName = $event" />
      <span v-if="conversation?.pwd_change_pending" class="shrink-0 text-[10px] text-amber-shadow dark:text-amber-light" data-test="project-move-pending">{{ t("projectDrag.pendingBadge") }}</span>
      <span class="shrink-0 text-[10px] text-warm-500 tabular-nums">{{ whenLabel(row.lastActive, t) }}</span>
    </button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import InlineName from "@/components/common/InlineName.vue"
import { historyRow, resumeNode, whenLabel } from "@/components/shell/history/historyRows"
import { useConversationsStore } from "@/stores/conversations"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"

/**
 * One stopped project session. A click opens the conversation or resumes
 * the saved session on its last node.
 */
const props = defineProps({ session: { type: Object, required: true }, conversation: { type: Object, default: null } })
const { t } = useI18n()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const busy = ref(false)
const editingName = ref(false)
const sessionTitle = useSessionTitle({ savedName: () => props.session.name })

const row = computed(() => historyRow(props.session))

async function open() {
  if (busy.value) return
  busy.value = true
  try {
    if (props.conversation) {
      await conversations.openSurface(props.conversation, "chat")
    } else {
      const id = await tabs.createSession({ kind: "resume", sessionName: props.session.name, attachMode: "chat", onNode: resumeNode(props.session, "") })
      if (id) void conversations.fetchAll({ force: true })
    }
  } catch (err) {
    ElMessage.error(t("sessions.resumeFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  } finally {
    busy.value = false
  }
}
</script>
