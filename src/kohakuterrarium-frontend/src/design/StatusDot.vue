<template>
  <span class="inline-flex items-center">
    <span class="inline-block w-2 h-2 rounded-full" :class="dotClass" :title="statusLabel" role="img" :aria-label="statusLabel" />
  </span>
</template>

<script setup>
import { IDLE_RING } from "@/design/signs"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  status: { type: String, default: "idle" },
})

const { t } = useI18n()

const dotClass = computed(() => {
  switch (props.status) {
    case "running":
    case "processing":
      return "bg-aquamarine"
    case "done":
      return "bg-sage"
    case "idle":
      return IDLE_RING
    case "error":
      return "bg-coral"
    case "stopped":
      return "bg-warm-400"
    default:
      return "bg-warm-400"
  }
})

const statusLabel = computed(() => {
  const key = `common.status.${props.status}`
  const label = t(key)
  // Fall back to the raw status string when a locale is missing the key.
  return label === key ? props.status : label
})
</script>
