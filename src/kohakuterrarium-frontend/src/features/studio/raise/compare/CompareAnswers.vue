<template>
  <div class="contents">
    <div v-if="instance" class="min-w-0" :style="{ gridRow: 1, gridColumn: column }"><ConfigNotes /></div>
    <SideRounds v-if="instance && tab" :tab-key="tab" :column="column" :second="second" @questions="$emit('questions', $event)" />
  </div>
</template>

<script setup>
import { toRef } from "vue"

import ConfigNotes from "@/features/session/ConfigNotes.vue"
import { useShowsSession } from "@/features/shell/waiting/shownBeside"
import SideRounds from "@/features/studio/raise/compare/SideRounds.vue"
import { useRaiseSession } from "@/features/studio/raise/talk/useRaiseSession"

/** The answers of one of two compared generations, as cells of the grid it stands in. */
const props = defineProps({
  sessionId: { type: String, required: true },
  /** Column of the grid, from 1. */
  column: { type: Number, required: true },
  /** Whether another side stands left of it. */
  second: { type: Boolean, default: false },
  /** Whether this side is on the screen. */
  visible: { type: Boolean, default: true },
})
defineEmits(["questions"])

const { instance, tab } = useRaiseSession(props.sessionId)
useShowsSession(props.sessionId, toRef(props, "visible"))
</script>
