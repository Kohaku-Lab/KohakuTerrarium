<template>
  <ActingFigure v-if="drawn && figure" :look="drawn" :situation="situation" :holds="holds" :size="figure" @greeted="wake" />
  <LookFace v-else-if="drawn" :id="look" :size="size" />
  <span v-else class="inline-flex items-center justify-center shrink-0" :class="state === 'working' ? 'text-aquamarine' : ''" :style="{ width: `${size}px`, height: `${size}px` }" data-test="gem-sign"><span class="i-carbon-gem" :style="{ fontSize: `${Math.round(size * SIGN)}px` }" /></span>
</template>

<script setup>
import { computed } from "vue"

import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { figureOfGem } from "@/features/gems/face/ofCreature"
import { situationOf } from "@/features/looks/play/situation"
import { useSleep } from "@/features/looks/play/useSleep"
import { lookOf } from "@/features/looks/store/catalog"
import { facesShown, looksShown } from "@/features/looks/store/shown"

/** A Gems as its dragon girl; without one, or with pictures off, as a cut gem in the colour of what it does. */
const props = defineProps({
  look: { type: String, default: "" },
  state: { type: String, default: "waiting" },
  // Its row, where the figure is to follow all that happens to it.
  gem: { type: Object, default: null },
  size: { type: Number, default: 24 },
  // The size of the whole figure, where there is room for one; else only the face is shown.
  figure: { type: Number, default: 0 },
})

// The part of its square that the sign fills, so that small it is as large as the icons around it.
const SIGN = 0.8
const STATES = { working: "processing", waiting: "idle", resting: "stopped", elsewhere: "stopped" }

const drawn = computed(() => ((props.figure ? looksShown : facesShown).value && lookOf(props.look)) || null)
const now = computed(() => {
  if (props.gem?.questions?.length) return "waiting"
  return props.state === "waiting" && props.gem?.failures ? "failed" : STATES[props.state]
})
const { holds, sleep } = figureOfGem(() => props.gem)
const { asleep, wake } = useSleep(() => ["idle", "failed"].includes(now.value), { ...sleep, naps: () => false })
const situation = computed(() => situationOf(now.value, asleep.value))
</script>
