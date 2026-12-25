<template>
  <span v-if="drawn" class="look-face" :style="{ width: `${size}px`, height: `${size}px`, backgroundColor: look?.color }" aria-hidden="true" :data-look="id">
    <img v-if="look" :src="look.files.face || undefined" alt="" draggable="false" data-kt-decor />
  </span>
  <slot v-else />
</template>

<script setup>
import { computed } from "vue"

import { lookOf, looksReady } from "@/features/looks/store/catalog"
import { facesShown, looksShown } from "@/features/looks/store/shown"

/** The face of a look for small places; what stands in the slot when faces are off or there is none. */
const props = defineProps({
  id: { type: String, default: "" },
  size: { type: Number, default: 20 },
  // Where the user chooses by it, it is there also without faces in lists.
  chosen: { type: Boolean, default: false },
})
const look = computed(() => lookOf(props.id))
// Its place is kept while the looks are still coming.
const drawn = computed(() => (props.chosen ? looksShown.value : facesShown.value) && !!props.id && (!!look.value || !looksReady(props.id)))
</script>

<style scoped>
.look-face {
  display: inline-block;
  flex: none;
  overflow: hidden;
  border-radius: 50%;
}
.look-face img {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
