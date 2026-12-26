<template>
  <button type="button" class="shrink-0" :class="can ? 'border-coral/30 text-coral hover:bg-coral/10 active:bg-coral/10' : 'border-transparent text-warm-500 dark:text-warm-400 cursor-default'" :aria-disabled="can ? undefined : 'true'" @click="can && $emit('stop')">{{ t(row.ended ? "status.ended" : row.cancelling ? "status.cancelling" : "status.stop") }}</button>
</template>

<script setup>
import { computed } from "vue"

import { useV2T } from "@/platform/i18n/sessionTexts"

/** The Stop of one row (`{ ended, cancelling }`). Once used up it says so in its place and keeps the keyboard's focus. */
const props = defineProps({ row: { type: Object, required: true } })
defineEmits(["stop"])

const t = useV2T()
const can = computed(() => !props.row.ended && !props.row.cancelling)
</script>
