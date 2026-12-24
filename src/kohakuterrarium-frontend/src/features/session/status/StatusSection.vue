<template>
  <section class="kt-v2-card overflow-hidden" :data-test="`status-${state}-${id}`">
    <header class="kt-v2-line flex items-center gap-2 px-4 h-10 border-b">
      <span :class="icon" class="text-warm-500" />
      <h3 class="kt-text-body font-semibold text-warm-700 dark:text-warm-200">{{ title }}</h3>
      <span v-if="count != null && !loading" class="kt-text-caption font-mono text-warm-400">{{ count }}</span>
      <span class="flex-1" />
      <slot name="actions" />
    </header>
    <div v-if="empty" class="flex flex-col items-center justify-center gap-1.5 py-8 kt-text-caption text-warm-400">
      <span :class="loading ? 'i-carbon-circle-dash animate-spin' : icon" class="kt-text-h2 opacity-60" />
      <span :role="loading ? 'status' : undefined">{{ loading ? t("common.loading") : emptyLabel }}</span>
    </div>
    <div v-else class="overflow-x-auto"><slot /></div>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** A whole-width Status card; with nothing to show it stays in place and says so, so the page keeps its shape. `loading`: an empty card whose rows are still to come. */
const { t } = useI18n()
const props = defineProps({
  id: { type: String, required: true },
  title: { type: String, required: true },
  icon: { type: String, default: "i-carbon-list" },
  count: { type: Number, default: null },
  empty: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  emptyLabel: { type: String, default: "" },
})
const state = computed(() => (!props.empty ? "section" : props.loading ? "loading" : "empty"))
</script>
