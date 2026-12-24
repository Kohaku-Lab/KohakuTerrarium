<template>
  <div :class="['group w-full px-3 py-1 text-left flex items-center gap-2 kt-text-body transition-colors cursor-default', wired ? 'text-warm-800 dark:text-warm-200' : 'text-warm-600 dark:text-warm-400', 'hover:bg-warm-200/40 dark:hover:bg-warm-800/50']" :title="titleText" @mouseenter="$emit('hover')" @mouseleave="$emit('leave')">
    <!-- Wired indicator dot -->
    <span :class="['shrink-0 w-1.5 h-1.5 rounded-full', wired ? 'bg-iolite-mark' : 'bg-transparent border border-warm-300 dark:border-warm-600']" aria-hidden="true" />
    <div v-if="icon" :class="[icon, 'kt-text-body shrink-0 opacity-70']" />
    <span :class="['flex-1 truncate font-mono kt-text-code', wired && 'font-medium']" @click="$emit('click')">
      {{ label }}
    </span>
    <!-- Source badge — visible on hover to avoid visual noise in the happy path -->
    <span v-if="sourceBadge" :class="['shrink-0 kt-text-micro font-medium uppercase tracking-wider px-1 py-0.5 rounded hover-only-action', sourceBadgeClass]" :title="source">
      {{ sourceBadge }}
    </span>
    <!-- Inline add / remove button — wired version is always visible
         (remove must remain reachable on touch); unwired version
         uses hover-only-action (which always shows on touch). -->
    <button :class="['shrink-0 w-8 h-8 sm:w-5 sm:h-5 inline-flex items-center justify-center rounded', wired ? 'text-iolite hover:text-coral hover:bg-coral/15' : 'text-warm-400 hover:text-iolite hover:bg-iolite/15 hover-only-action']" :title="wired ? t('studio.creature.detail.remove') : t('studio.creature.detail.add')" @click.stop="$emit('click')">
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
})

defineEmits(["hover", "leave", "click"])

const titleText = computed(() => {
  const parts = []
  if (props.description) parts.push(props.description)
  if (props.source && props.source !== "builtin") parts.push(`(${props.source})`)
  return parts.join("\n")
})

const sourceBadge = computed(() => {
  if (!props.source || props.source === "builtin") return ""
  if (props.source === "workspace" || props.source === "workspace-manifest") return "ws"
  if (props.source.startsWith("package:")) return "pkg"
  return ""
})

const sourceBadgeClass = computed(() => {
  if (props.source === "workspace" || props.source === "workspace-manifest") {
    return "bg-sage/20 text-sage-shadow dark:text-sage"
  }
  if (props.source.startsWith("package:")) {
    return "bg-taaffeite/20 text-taaffeite-shadow dark:text-taaffeite"
  }
  return ""
})
</script>
