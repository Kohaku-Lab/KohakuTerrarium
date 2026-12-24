<template>
  <span v-if="ids.length && looksShown" class="look-pair" :class="{ 'look-pair--two': ids.length > 1 }" aria-hidden="true">
    <LookFace v-for="id in ids" :id="id" :key="id" :size="ids.length > 1 ? 16 : 22" />
    <span v-if="$slots.default" class="look-pair__mark"><slot /></span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import LookFace from "@/features/looks/figure/LookFace.vue"
import { looksShown } from "@/features/looks/store/shown"

/** Who is in a session, as one face or two in the same place; privileged creatures come first. The slot lies on their corner. */
const props = defineProps({ creatures: { type: Array, default: () => [] } })
const ids = computed(() => {
  const ranked = [...props.creatures].sort((a, b) => Number(!!b.is_privileged) - Number(!!a.is_privileged))
  return [...new Set(ranked.map((one) => one.look).filter(Boolean))].slice(0, 2)
})
</script>

<style scoped>
.look-pair {
  position: relative;
  display: inline-flex;
  flex: none;
  width: 24px;
  height: 24px;
  align-items: center;
  justify-content: center;
}
.look-pair--two > :nth-child(1) {
  position: absolute;
  top: 0;
  left: 0;
  z-index: 1;
}
.look-pair--two > :nth-child(2) {
  position: absolute;
  right: 0;
  bottom: 0;
}
.look-pair__mark {
  position: absolute;
  right: -1px;
  bottom: -1px;
  z-index: 2;
  display: flex;
  padding: 1.5px;
  border-radius: 50%;
  background: var(--look-under);
}
</style>
