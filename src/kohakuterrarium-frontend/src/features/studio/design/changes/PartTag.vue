<template>
  <span class="shrink-0 flex items-center gap-2 kt-text-caption st-mute" data-test="design-changed">
    {{ text || t("design.changed") }}
    <button type="button" class="st-link kt-tap-around disabled:opacity-40" :disabled="units.taking.value || building" data-control="studio.back" data-test="design-take-back" @click="units.takeBack(ids)">{{ t("raise.change.back") }}</button>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** Beside what the keeper changed: that it did, and the button that takes the pieces `ids` back. */
defineProps({
  ids: { type: Array, required: true },
  text: { type: String, default: "" },
})

const { t } = useI18n()
const { raised, units } = useDesign()
const building = computed(() => !!raised.state.value?.keeper?.busy)
</script>
