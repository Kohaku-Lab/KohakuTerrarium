<template>
  <span class="shrink-0" :class="MARKS[state]" />
</template>

<script setup>
/** How a job stands: running, done, failed or stopped. */
defineProps({ state: { type: String, required: true } })

const MARKS = {
  running: "i-carbon-circle-dash animate-spin text-aquamarine",
  done: "i-carbon-checkmark text-warm-500",
  error: "i-carbon-warning-alt text-coral",
  stopped: "i-carbon-stop-outline text-warm-500",
}
</script>
