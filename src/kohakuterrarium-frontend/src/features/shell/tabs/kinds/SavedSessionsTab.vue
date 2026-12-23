<template>
  <HistoryPage :tab="tab" />
</template>

<script setup>
import HistoryPage from "@/features/history/list/HistoryPage.vue"

defineProps({ tab: { type: Object, required: true } })
</script>
