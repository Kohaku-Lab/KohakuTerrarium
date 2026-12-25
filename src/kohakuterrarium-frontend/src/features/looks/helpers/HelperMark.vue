<template>
  <SmallAnimal v-if="kind && facesShown" :kind="kind" :height="height" still :data-test="`helper-mark-${kind}`" />
  <slot v-else />
</template>

<script setup>
import SmallAnimal from "@/features/looks/helpers/SmallAnimal.vue"
import { facesShown } from "@/features/looks/store/shown"

/** The sign of a sub-agent (`axolotl`) or a background command (`fish`) in lists; the slot when faces are off or it is neither. */
defineProps({
  kind: { type: String, default: "" },
  height: { type: Number, default: 18 },
})
</script>
