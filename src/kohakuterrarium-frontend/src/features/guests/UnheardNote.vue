<template>
  <p v-if="said" class="m-0 px-1 self-end max-w-full flex items-start gap-1.5 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="unheard-note">
    <span class="i-carbon-time shrink-0 mt-[2px]" aria-hidden="true" /><span class="min-w-0 break-words">{{ said }}</span>
  </p>
</template>

<script setup>
import { computed } from "vue"

import { deafSince } from "@/features/symbionts/model/presence"
import { useI18n } from "@/platform/i18n/i18n"

/** Under what the user wrote to the outside agent `name`: when it reads that, as long as it has not. */
const props = defineProps({ name: { type: String, required: true }, row: { type: Object, default: null } })

const { t, locale } = useI18n()
const said = computed(() => {
  const { row, name } = props
  if (!row?.unheard || row.waiting || row.left) return ""
  const since = { name, since: deafSince(row, locale.value) }
  return t(row.works ? "guests.unheardBusy" : "guests.unheard", since)
})
</script>
