<template>
  <ActingFigure v-if="drawn && figure" :look="drawn" :situation="situation" :size="figure" />
  <LookFace v-else-if="drawn" :id="look" :size="size" />
  <!-- eslint-disable-next-line vue/no-v-html -- drawn by our own function from fixed words -->
  <span v-else class="inline-flex shrink-0" v-html="drawing" />
</template>

<script setup>
import { computed } from "vue"

import { drawCreature } from "../../../../../../art/creatures/index.mjs"
import "../../../../../../art/creatures/creatures.css"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { situationOf } from "@/features/looks/play/situation"
import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"

/** A Gem as its look; without one, or with pictures off, as a small creature that swims while it works. */
const props = defineProps({
  look: { type: String, default: "" },
  state: { type: String, default: "waiting" },
  size: { type: Number, default: 24 },
  // The size of the whole figure, where there is room for one; else only the face is shown.
  figure: { type: Number, default: 0 },
  part: { type: String, default: undefined },
  still: { type: Boolean, default: false },
})

const STATES = { working: "processing", waiting: "idle", resting: "stopped", elsewhere: "stopped" }

const drawn = computed(() => (looksShown.value && lookOf(props.look)) || null)
const situation = computed(() => situationOf(STATES[props.state]))
const drawing = computed(() => drawCreature({ privileged: true, tools: 5 }, { size: props.size, part: props.part, still: props.still, state: props.state === "working" ? "working" : "idle" }))
</script>
