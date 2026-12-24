<template>
  <span v-if="asksUser(creature)" class="i-carbon-warning-alt text-amber shrink-0" :class="large ? 'text-2xl' : 'text-sm'" role="img" :title="words" :aria-label="words" data-test="graph-asks" />
  <span v-else-if="!asksOnly" class="rounded-full shrink-0" :class="[statusStyle(shownStatus(creature)).dot, large ? 'w-3.5 h-3.5' : 'w-2 h-2']" :title="words" />
</template>

<script setup>
import { computed } from "vue"

import { asksUser, shownStatus, statusStyle } from "@/features/session/model/creatureStatus"
import { useStatusText } from "@/features/graph/useStatusText"

/** The sign of a creature beside its name: a warning sign while it waits for the user, else the dot of its status (none with `asksOnly`). */
const props = defineProps({
  creature: { type: Object, required: true },
  large: { type: Boolean, default: false },
  asksOnly: { type: Boolean, default: false },
})

const statusText = useStatusText()
const words = computed(() => statusText(props.creature))
</script>
