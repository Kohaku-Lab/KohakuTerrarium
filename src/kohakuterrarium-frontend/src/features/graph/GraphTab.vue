<template>
  <AllGraphs v-if="isCompact && !tab.target" />
  <GraphSurface v-else :store-key="tab.id" :session-id="tab.target || null" />
</template>

<script setup>
import GraphSurface from "@/features/graph/GraphSurface.vue"
import AllGraphs from "@/features/lab/touch/AllGraphs.vue"
import { useDensity } from "@/platform/device/useDensity"

/** The graph of one session or of all; a phone lists the sessions, each with its own small graph. */
defineProps({ tab: { type: Object, required: true } })

const { isCompact } = useDensity()
</script>
