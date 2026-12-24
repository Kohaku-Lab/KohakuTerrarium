<template>
  <div class="h-full min-h-0 flex flex-col" :data-test="testId">
    <TouchHeader @back="$emit('back')">
      <template v-if="$slots.title" #title><slot name="title" /></template>
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </TouchHeader>
    <div class="kt-v2-canvas flex-1 min-h-0 flex flex-col overflow-hidden"><slot /></div>
  </div>
</template>

<script setup>
import TouchHeader from "@/features/shell/touch/TouchHeader.vue"

/** What `TouchPage` is, for a page that is a tab of the shell and lies over nothing: Back is the shell's. */
defineProps({ testId: { type: String, default: "touch-frame" } })
defineEmits(["back"])
</script>
