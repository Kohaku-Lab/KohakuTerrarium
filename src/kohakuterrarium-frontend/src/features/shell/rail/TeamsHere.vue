<template>
  <div v-if="teams.length" class="flex flex-col" data-test="teams-here">
    <button v-for="row in teams" :key="row.id" type="button" class="w-full min-w-0 [@media(pointer:coarse)]:min-h-11 flex items-center gap-2 py-1 text-left text-warm-600 dark:text-warm-400 hover:text-iolite dark:hover:text-iolite-light hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :class="touch ? 'min-h-11 px-4 text-[15px]' : 'px-3 kt-text-caption'" :title="teamHere(t, row)" :data-test="`team-here-${row.saved_name || row.id}`" @click.stop="open(row)">
      <span class="i-carbon-group shrink-0" />
      <span class="min-w-0 line-clamp-2 [overflow-wrap:anywhere]">{{ teamHere(t, row) }}</span>
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { tellNotResumed } from "@/features/shell/resume/notResumed"
import { teamHere } from "@/features/shell/store/sessionLabels"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useI18n } from "@/platform/i18n/i18n"

/** The teams of other projects that have creatures at work in this one; a click opens the chat of one. `touch`: with the sizes of the phone's lists. */
const props = defineProps({ projectId: { type: String, required: true }, touch: Boolean })

const { t } = useI18n()
const conversations = useConversationsStore()
const teams = computed(() => conversations.teamsIn(props.projectId))

async function open(row) {
  try {
    await conversations.openSurface(row, "chat")
  } catch (err) {
    tellNotResumed(t, err)
  }
}
</script>
