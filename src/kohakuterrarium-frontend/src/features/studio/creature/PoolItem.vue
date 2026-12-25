<template>
  <div :class="['group w-full px-3 py-1 [@media(pointer:coarse)]:py-0 text-left flex items-center gap-2 kt-text-body transition-colors cursor-default', wired ? 'text-warm-800 dark:text-warm-200' : 'text-warm-600 dark:text-warm-400', 'hover:bg-warm-200/40 dark:hover:bg-warm-800/50', described && 'min-h-9 cursor-pointer']" :title="titleText" @click="described && $emit('click')">
    <!-- Wired indicator dot -->
    <span :class="['shrink-0 w-1.5 h-1.5 rounded-full', wired ? 'bg-iolite-mark' : 'bg-transparent border border-warm-300 dark:border-warm-600']" aria-hidden="true" />
    <div v-if="icon" :class="[icon, 'kt-text-body shrink-0 opacity-70']" />
    <span :class="[described ? 'shrink-0 max-w-[45%]' : 'flex-1', 'truncate kt-text-code', plain ? '' : 'font-mono', wired && 'font-medium']" @click.stop="$emit('click')">
      {{ label }}
    </span>
    <span v-if="described" class="flex-1 min-w-0 truncate kt-text-caption text-warm-500">{{ description }}</span>
    <button :class="['shrink-0 w-8 h-8 sm:w-5 sm:h-5 inline-flex items-center justify-center rounded', wired ? 'text-iolite hover:text-coral hover:bg-coral/15' : ['text-warm-400 hover:text-iolite hover:bg-iolite/15', described ? '' : 'hover-only-action']]" :title="wired ? t('studio.creature.detail.remove') : t('studio.creature.detail.add')" @click.stop="$emit('click')">
      <div :class="[wired ? 'i-carbon-subtract' : 'i-carbon-add', 'kt-text-emphasis sm:kt-text-body']" />
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  label: { type: String, required: true },
  description: { type: String, default: "" },
  wired: { type: Boolean, default: false },
  icon: { type: String, default: "" },
  /** "builtin" | "workspace" | "workspace-manifest" | "package:<name>" | "" */
  source: { type: String, default: "" },
  /** The label is a word, not a name in a file. */
  plain: Boolean,
  /** The description stands beside the name. */
  described: Boolean,
})

defineEmits(["click"])

const titleText = computed(() => {
  const parts = []
  if (props.description) parts.push(props.description)
  if (props.source.startsWith("package:")) parts.push(props.source.slice("package:".length))
  return parts.join("\n")
})
</script>
