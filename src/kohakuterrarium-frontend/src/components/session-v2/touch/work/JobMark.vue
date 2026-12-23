<template>
  <span class="shrink-0" :class="MARKS[state]" />
</template>

<script setup>
/** How a job stands: running, done, failed, stopped or never started. */
defineProps({ state: { type: String, required: true } })

const MARKS = {
  running: "i-carbon-circle-dash animate-spin text-aquamarine",
  done: "i-carbon-checkmark text-sage",
  error: "i-carbon-warning-alt text-coral",
  stopped: "i-carbon-stop-outline text-warm-500",
  notStarted: "i-carbon-circle-dash text-warm-500",
}
</script>
