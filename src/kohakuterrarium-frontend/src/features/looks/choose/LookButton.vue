<template>
  <button v-if="changes" type="button" class="look-button kt-tap-around" :title="t('looks.change')" :aria-label="t('looks.change')" data-test="look-button" @click="$emit('change')">
    <LookFace :id="look" :size="size"><slot /></LookFace>
  </button>
  <LookFace v-else :id="look" :size="size"><slot /></LookFace>
</template>

<script setup>
import LookFace from "@/features/looks/figure/LookFace.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A face that leads to the choice of another look, a plain one unless it `changes`. */
defineProps({
  look: { type: String, default: "" },
  size: { type: Number, default: 20 },
  changes: { type: Boolean, default: false },
})
defineEmits(["change"])
const { t } = useI18n()
</script>

<style scoped>
.look-button {
  display: inline-flex;
  flex: none;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}
/* The mark of KT is a tile. */
.look-button:has(> img) {
  border-radius: 22.5%;
}
.look-button:hover {
  box-shadow: 0 0 0 2px var(--kg-mark-iolite, var(--kg-ink-iolite));
}
</style>
