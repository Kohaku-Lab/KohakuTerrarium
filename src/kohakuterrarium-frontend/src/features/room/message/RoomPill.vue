<template>
  <div class="room-pill-rest sticky h-0 z-[6]">
    <button v-if="shown" type="button" class="room-pill kt-v2-float kt-v2-edge absolute flex items-center gap-1.5 rounded-full border shadow-md whitespace-nowrap text-warm-700 dark:text-warm-200 hover:text-iolite dark:hover:text-iolite-light" :disabled="shown.kind === 'finding'" :data-test="`room-pill-${shown.kind}`" @click="shown.run"><span :class="shown.icon" />{{ shown.text }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useRoom } from "@/features/room/model/room"
import { useV2T } from "@/features/session/model/v2Strings"

/** The one line over the composer of a room: the way back after going to a quoted message, that one is being looked for, or that something new came below. */
const props = defineProps({ hasNew: { type: Boolean, default: false } })
const emit = defineEmits(["latest"])

const t = useV2T()
const room = useRoom()
const shown = computed(() => {
  const pill = room.pill.value
  if (pill?.kind === "finding") return { kind: "finding", icon: "i-carbon-circle-dash animate-spin", text: t("room.finding") }
  if (pill?.kind === "back") return { kind: "back", icon: "i-carbon-arrow-down", text: t("room.back"), run: room.goBack }
  if (props.hasNew) return { kind: "new", icon: "i-carbon-arrow-down", text: t("room.newBelow"), run: () => emit("latest") }
  return null
})
</script>

<style scoped>
/* A sticky offset counts from inside the scroller's padding. */
.room-pill-rest {
  bottom: calc(-1 * var(--kt-v2-tail-clearance, 0px));
}
.room-pill {
  bottom: 0.5rem;
  /* In the middle, or left of an open window. */
  left: min(50%, 100% - var(--kt-v2-over, 0px) - 5.5rem);
  min-height: 2.125rem;
  padding: 0 0.875rem;
  transform: translateX(-50%);
  font: inherit;
  font-size: var(--kt-fs-body);
  cursor: pointer;
}
@media (pointer: coarse) {
  .room-pill {
    min-height: 2.75rem;
  }
}
</style>
