<template>
  <div class="min-w-0 px-3 py-2 flex items-center gap-2" :data-test="`raise-compare-${place}`">
    <KSelect class="flex-1 min-w-0" :model-value="side.generation" :options="options" :disabled="busy" :title="label" :label="t('raise.compare.which')" :data-test="`raise-compare-which-${place}`" @update:model-value="$emit('choose', $event)" />
    <KButton class="shrink-0" variant="secondary" icon="i-carbon-checkmark" :disabled="busy" :data-test="`raise-compare-keep-${place}`" @click="$emit('keep')">{{ t("raise.compare.keep") }}</KButton>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { generationText } from "@/features/studio/raise/compare/generationText"
import { useI18n } from "@/platform/i18n/i18n"

/** Over the answers of one of two compared generations: which one it is, and the button that keeps it. */
const props = defineProps({
  /** "left" or "right". */
  place: { type: String, required: true },
  /** `{generation, session_id, busy, asks}`. */
  side: { type: Object, required: true },
  /** Those there are, the newest first. */
  generations: { type: Array, required: true },
  /** The generation on the other side. */
  other: { type: String, required: true },
  busy: { type: Boolean, default: false },
})
defineEmits(["choose", "keep"])

const { t, locale } = useI18n()
const options = computed(() => props.generations.map((one) => ({ value: one.id, label: generationText(one, t, locale.value), disabled: one.id === props.other })))
const label = computed(() => options.value.find((one) => one.value === props.side.generation)?.label || "")
</script>
