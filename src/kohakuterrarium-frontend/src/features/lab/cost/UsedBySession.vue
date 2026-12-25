<template>
  <ul class="m-0 p-0 list-none" data-test="lab-cost-sessions">
    <li v-for="one in sessions" :key="one.name">
      <component :is="one.name || hasStudio ? 'button' : 'div'" type="button" class="kt-v2-line w-full px-3.5 py-2 border-x-0 border-t-0 border-b bg-transparent text-left" :class="one.name || hasStudio ? 'hover:bg-warm-50 dark:hover:bg-warm-800/40' : ''" :data-test="`lab-cost-${one.name || 'studio'}`" @click="open(one)">
        <span class="block truncate kt-text-body text-warm-800 dark:text-warm-100">{{ nameOf(one) }}</span>
        <span class="block kt-text-caption text-warm-500">{{ [under(one), one.said].filter(Boolean).join(" · ") }}</span>
      </component>
    </li>
    <li v-if="unread" class="px-3.5 py-2 kt-text-caption text-warm-500">{{ t("lab.cost.unread", { n: unread }) }}</li>
  </ul>
</template>

<script setup>
import { openSaved } from "@/features/history/list/openSaved"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What each session used (`useUsedSince`), the largest first; a click opens the session.
 * The one without a name is all of Studio, and opens that where the shell has it.
 */
defineProps({ sessions: { type: Array, required: true }, unread: { type: Number, default: 0 } })
const emit = defineEmits(["opened"])

const { t } = useI18n()
const { hasStudio } = useShellKind()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const runningOf = (one) => conversations.rows.find((row) => row.is_live && row.saved_name === one.name)
const givenName = (one) => runningOf(one)?.title || one.title
// As the Lab lists its sessions: the name the user gave it, what it is about below that.
const nameOf = (one) => givenName(one) || one.summary || one.name
const under = (one) => (one.summary !== nameOf(one) && one.summary) || ""

function open(one) {
  if (!one.name) {
    if (hasStudio.value) setAppMode("studio")
    return
  }
  const row = runningOf(one)
  emit("opened")
  if (row) void tabs.openSurface(row.runtime_id, "chat")
  else openSaved({ key: one.name, label: nameOf(one) })
}
</script>
