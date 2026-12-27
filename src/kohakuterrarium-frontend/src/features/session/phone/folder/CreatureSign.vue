<template>
  <span class="relative inline-flex" aria-hidden="true">
    <LookFace :id="look" :size="28"><CreatureMark :state="state" class="text-[20px]" /></LookFace>
    <span v-if="pictured" class="kt-sign-state kt-v2-canvas absolute flex items-center justify-center rounded-full text-[12px]"><CreatureMark :state="state" /></span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { facesShown } from "@/features/looks/store/shown"

/** A creature in the folder of a chat: its face with how it stands at the corner, or that alone. */
const props = defineProps({ look: { type: String, default: "" }, state: { type: String, required: true } })
const pictured = computed(() => facesShown.value && !!props.look)
</script>

<style scoped>
.kt-sign-state {
  right: -7px;
  bottom: -4px;
  width: 15px;
  height: 15px;
}
</style>
