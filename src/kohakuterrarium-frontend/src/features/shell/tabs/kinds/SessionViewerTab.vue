<template>
  <SessionViewerPage :session-name-prop="tab.name" />
</template>

<script setup>
import SessionViewerPage from "@/features/history/viewer/pages/SessionViewerPage.vue"

defineProps({ tab: { type: Object, required: true } })
</script>
