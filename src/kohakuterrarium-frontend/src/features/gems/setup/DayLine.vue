<template>
  <span class="block relative h-4 mx-1" aria-hidden="true">
    <span class="absolute inset-x-0 top-1/2 border-t kt-v2-line" />
    <span v-for="at in own" :key="`o${at}`" class="absolute top-1/2 w-2 h-2 -mt-1 -ml-1 rounded-full bg-aquamarine" :style="{ left: `${place(at)}%` }" />
    <span v-for="at in fixed" :key="`f${at}`" class="absolute top-1/2 w-2.5 h-2.5 -mt-[5px] -ml-[5px] rounded-full border-2 border-solid border-amber bg-[var(--v2-card)]" :style="{ left: `${place(at)}%` }" />
  </span>
</template>

<script setup>
import { computed } from "vue"

/** A day from 6 to 24 o'clock: rings are fixed times, dots are examples of what the Gem adds itself. */
const props = defineProps({ rhythm: { type: String, required: true }, fixed: { type: Array, required: true } })

const EXAMPLES = {
  patrol: [],
  day: ["10:40", "13:30", "15:30"],
  steady: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00"],
}
const own = computed(() => EXAMPLES[props.rhythm].filter((at) => !props.fixed.includes(at)))

function place(time) {
  const [hours, minutes] = time.split(":").map(Number)
  return Math.min(100, Math.max(0, ((hours + minutes / 60 - 6) / 18) * 100))
}
</script>
