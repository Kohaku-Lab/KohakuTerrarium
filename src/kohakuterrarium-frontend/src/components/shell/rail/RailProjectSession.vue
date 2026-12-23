<template>
  <div :data-test="`project-session-${session.name}`" :draggable="!editingName" @click.self="open" @contextmenu="onContextMenu">
    <button type="button" class="w-full flex items-center gap-2 pl-3 pr-3 py-1 text-left hover:bg-warm-300/50 dark:hover:bg-warm-700/50 disabled:cursor-wait" :class="busy ? 'opacity-70' : ''" :disabled="busy" :title="row.label" @click="open">
      <span class="w-1.5 h-1.5 rounded-full shrink-0 bg-warm-400" />
      <InlineName defer-click class="flex-1 min-w-0 truncate text-[12px] text-warm-700 dark:text-warm-300" :value="row.label" :rename="sessionTitle.rename" @activate="open" @editing="editingName = $event" />
      <span v-if="conversation?.pwd_change_pending" class="shrink-0 text-[10px] text-amber-shadow dark:text-amber-light" data-test="project-move-pending">{{ t("projectDrag.pendingBadge") }}</span>
      <span v-if="away" class="shrink-0 text-[10px] text-warm-500" :title="awaySentence(away)" data-test="project-session-away">{{ t("lab.history.status.away") }}</span>
      <span v-else class="shrink-0 text-[10px] text-warm-500 tabular-nums">{{ whenLabel(row.lastActive, t) }}</span>
    </button>

    <Teleport to="body">
      <div v-if="menuAt" ref="backdropEl" class="fixed inset-0 z-[60]" @click.stop="menuAt = null" @contextmenu.prevent.stop="menuAt = null">
        <div ref="menuEl" class="absolute box-border max-w-[calc(100%-8px)] max-h-[calc(100%-8px)] overflow-auto w-52 bg-warm-50 dark:bg-warm-900 border border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 text-xs" data-test="session-menu" @click.stop @contextmenu.prevent.stop>
          <div class="px-3 py-1 text-warm-400 truncate text-[10px] uppercase tracking-wider border-b border-warm-200 dark:border-warm-700 mb-1">{{ row.label }}</div>
          <button v-for="item in menuItems" :key="item.id" type="button" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-100 dark:hover:bg-warm-800 text-coral" :data-test="`session-action-${item.id}`" @click="choose(item.id)"><span class="i-carbon-trash-can" />{{ item.label }}</button>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { useMachineTexts } from "@/components/cluster/away/useMachineTexts"
import InlineName from "@/components/common/InlineName.vue"
import { historyRow, resumeNode, whenLabel } from "@/components/shell/history/historyRows"
import { sessionMenuItems } from "@/components/shell/rail/sessionMenu"
import { contextMenuAnchor, useFloatingMenu } from "@/composables/useFloatingMenu"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useSessionDeleteStore } from "@/stores/sessionDelete"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"
import { sessionAPI } from "@/utils/api"
import { nativeMenuSupported, showNativeMenu } from "@/utils/nativeMenu"

/**
 * One stopped project session. A click opens the conversation or resumes
 * the saved session on its last node; the right-click menu deletes its data
 * when `deletable`, and `deleted` tells the owner to drop its cached row.
 * Other lists that show the session learn of it from the session-delete store.
 */
const props = defineProps({ session: { type: Object, required: true }, conversation: { type: Object, default: null }, deletable: { type: Boolean, default: false } })
const emit = defineEmits(["deleted"])
const { t } = useI18n()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const busy = ref(false)
const editingName = ref(false)
const sessionTitle = useSessionTitle({ savedName: () => props.session.name })
const menuAt = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => menuAt.value, onClose: () => (menuAt.value = null) })

const row = computed(() => historyRow(props.session))
const { awaySentence } = useMachineTexts()
const away = computed(() => useClusterStore().awayOf(props.session.name))
const menuItems = computed(() => sessionMenuItems(t))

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

function onContextMenu(event) {
  if (!props.deletable) return
  event.preventDefault()
  void openMenu(contextMenuAnchor(event))
}

async function openMenu(anchor) {
  if (nativeMenuSupported()) {
    const items = menuItems.value.map((item) => ({ id: item.id, label: item.label }))
    if (await showNativeMenu(items, choose)) return
  }
  menuAt.value = anchor
}

async function remove() {
  const name = props.session.name
  try {
    await ElMessageBox.confirm(t("sessions.deleteConfirm", { name }), t("common.delete"), { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  try {
    await sessionAPI.delete(name)
    ElMessage.success(t("sessions.deleted"))
  } catch (err) {
    ElMessage.error(t("sessions.deleteFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
    return
  }
  useSessionDeleteStore().completed = { name }
  emit("deleted", name)
}

function choose(id) {
  menuAt.value = null
  if (id === "delete") return void remove()
}
</script>
