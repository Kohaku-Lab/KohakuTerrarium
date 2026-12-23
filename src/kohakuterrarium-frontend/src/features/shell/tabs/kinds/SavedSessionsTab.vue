<template>
  <HistoryTouch v-if="isCompact" :tab="tab" />
  <HistoryPage v-else :tab="tab" />
</template>

<script setup>
import HistoryPage from "@/features/history/list/HistoryPage.vue"
import HistoryTouch from "@/features/history/list/touch/HistoryTouch.vue"
import { useDensity } from "@/platform/device/useDensity"

/** The History tab in the layout of the device. */
defineProps({ tab: { type: Object, required: true } })

const { isCompact } = useDensity()
</script>
