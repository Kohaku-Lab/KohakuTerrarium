<template>
  <section data-test="symbiont-work">
    <h2 v-if="!bare" class="m-0 mb-1 kt-text-caption font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ t("symbionts.work") }}</h2>
    <ul class="m-0 p-0 list-none">
      <li v-for="item in ordered" :key="item.id" class="kt-v2-line border-b last:border-b-0 py-2 flex items-start gap-2">
        <span class="mt-[3px] shrink-0" :class="ICONS[item.state] || 'i-carbon-circle-outline text-warm-500'" />
        <span class="min-w-0">
          <span class="block kt-text-body leading-[1.1875rem] break-words" :class="isOpen(item) ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500 line-through'">{{ item.what }}</span>
          <span v-if="item.note" class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ item.note }}</span>
        </span>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What the agent has taken on, as it wrote it down itself; `bare` without the heading. */
const props = defineProps({ items: { type: Array, required: true }, bare: { type: Boolean, default: false } })

const ICONS = {
  done: "i-carbon-checkmark text-sage-ink",
  dropped: "i-carbon-close text-warm-500",
  stopped_by_user: "i-carbon-stop text-warm-500",
}
const { t } = useI18n()
const isOpen = (item) => !(item.state in ICONS)
const ordered = computed(() => [...props.items].sort((a, b) => isOpen(b) - isOpen(a) || b.changed - a.changed))
</script>
