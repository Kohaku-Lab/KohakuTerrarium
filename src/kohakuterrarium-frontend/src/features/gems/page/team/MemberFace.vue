<template>
  <span class="relative w-6 h-6 shrink-0 flex items-center justify-center" :title="creature.name">
    <LookFace :id="creature.look" :size="24"><span class="i-carbon-bot kt-text-title" /></LookFace>
    <span class="kt-v2-panel absolute -right-1 -bottom-1 w-3.5 h-3.5 rounded-full flex items-center justify-center"><CreatureMark :state="state" class="kt-text-micro" /></span>
  </span>
</template>

<script setup>
import CreatureMark from "@/design/marks/CreatureMark.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"

/** The picture of a creature with what it does now. */
defineProps({ creature: { type: Object, required: true }, state: { type: String, required: true } })
</script>
