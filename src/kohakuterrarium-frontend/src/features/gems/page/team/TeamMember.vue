<template>
  <button type="button" class="w-full min-h-11 px-2 py-1.5 rounded-lg flex items-center gap-2.5 text-left" :class="on ? 'bg-iolite/12' : 'hover:bg-warm-200/60 dark:hover:bg-warm-800'" :aria-current="on || undefined" :data-test="`gem-member-${row.key}`">
    <span v-if="row.channel" class="w-6 shrink-0 text-center font-semibold text-aquamarine-shadow dark:text-aquamarine-light">#</span>
    <MemberFace v-else :creature="row.creature" :state="row.state" />
    <span class="flex-1 min-w-0">
      <span class="block truncate kt-text-body" :class="on ? 'text-iolite-shadow dark:text-iolite-light font-medium' : 'text-warm-800 dark:text-warm-100'">{{ row.name }}</span>
      <span v-if="says" class="block truncate kt-text-caption" :class="row.state === 'waiting' ? 'text-amber-shadow dark:text-amber-light' : 'text-warm-600 dark:text-warm-400'">{{ says }}</span>
    </span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { stateWords } from "@/design/stateWords"
import MemberFace from "@/features/gems/page/team/MemberFace.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** One creature or channel of a team as a row: who it is and what it does, or what it asks. */
const props = defineProps({
  // `{ name, creature, state, asks, ended }`, or `{ name, channel }`.
  row: { type: Object, required: true },
  on: { type: Boolean, default: false },
})

const { t } = useI18n()
const says = computed(() => {
  const { channel, state, asks, ended } = props.row
  if (channel) return ""
  if (["waiting", "asked"].includes(state)) return asks || t("gems.team.waits")
  if (state === "processing") return t("gems.team.works")
  if (state === "idle") return ended ? t("gems.team.done") : ""
  return stateWords(state, t)
})
</script>
