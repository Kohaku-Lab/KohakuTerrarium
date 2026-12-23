<template>
  <!-- eslint-disable-next-line vue/no-v-html -- drawn by our own function from fixed words -->
  <span class="inline-flex shrink-0" v-html="drawing" />
</template>

<script setup>
import { computed } from "vue"

import { drawCreature } from "../../../../../../art/creatures/index.mjs"
import "../../../../../../art/creatures/creatures.css"

/** The Gem as the creature it is: it swims while it works and sleeps in between. */
const props = defineProps({
  state: { type: String, default: "waiting" },
  size: { type: Number, default: 24 },
  part: { type: String, default: undefined },
  still: { type: Boolean, default: false },
})

const drawing = computed(() => drawCreature({ privileged: true, tools: 5 }, { size: props.size, part: props.part, still: props.still, state: props.state === "working" ? "working" : "idle" }))
</script>
