<template><slot /></template>

<script setup>
import { computed, provide } from "vue"

import { LAYER_COVERED, LAYER_Z } from "@/components/common/sheet/layerZ"
import { provideSessionV2, useSessionV2 } from "@/components/session-v2/model/sessionContext"

/** One layer over a phone session: gives the sheet or page in it its height in the stack, whether a page covers it, and how many sheets its run holds. */
const props = defineProps({ depth: { type: Number, default: 1 }, z: { type: Number, required: true }, covered: { type: Boolean, default: false } })
provide(
  LAYER_COVERED,
  computed(() => props.covered),
)
provide(
  LAYER_Z,
  computed(() => props.z),
)
provideSessionV2({ ...useSessionV2(), sheetDepth: computed(() => props.depth) })
</script>
