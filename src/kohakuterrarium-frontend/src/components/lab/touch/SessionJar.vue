<template>
  <span class="kt-v2-card kt-v2-edge shrink-0 border flex flex-wrap content-center justify-center" :class="small ? 'w-[30px] h-[30px] !rounded-lg gap-[3px] p-1' : 'w-10 h-10 !rounded-[9px] gap-1 p-1.5'" aria-hidden="true">
    <span v-for="c in creatures.slice(0, MAX)" :key="c.id || c.name" class="rounded-full" :class="[small ? 'w-[5px] h-[5px]' : 'w-1.5 h-1.5', waiting.includes(c.name) ? 'ring-2 ring-amber' : statusStyle(c.status).dot]" />
  </span>
</template>

<script setup>
import { statusStyle } from "@/components/graph/graphTheme"

/** A session in its glass: one dot per creature in the colour of its status, a ring for one that waits for the user. */
const MAX = 9
defineProps({
  creatures: { type: Array, required: true },
  waiting: { type: Array, default: () => [] },
  small: { type: Boolean, default: false },
})
</script>
