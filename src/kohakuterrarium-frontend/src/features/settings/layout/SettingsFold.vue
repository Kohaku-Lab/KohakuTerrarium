<template>
  <section class="flex flex-col gap-6">
    <button type="button" class="kt-v2-card w-full min-h-11 px-4 py-3 flex items-center gap-3 text-left cursor-pointer" :aria-expanded="open" data-settings-fold @click="open = !open">
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ title || t("software.advanced.title") }}</span>
        <span class="mt-0.5 flex flex-wrap gap-x-4 kt-text-caption text-warm-500"
          ><span v-for="name in inside.filter(Boolean)" :key="name">{{ name }}</span></span
        >
      </span>
      <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <slot v-if="open" />
  </section>
</template>

<script setup>
import { ref, watch } from "vue"

import { step } from "@/features/pointing/pointing"
import { askedAnchor } from "@/features/settings/store/settingsNav"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The part of a settings page that few people need, folded: its line names what is `inside`.
 * It opens for whoever is led to one of its `places`, and while `needed`.
 */
const props = defineProps({
  title: { type: String, default: "" },
  inside: { type: Array, required: true },
  places: { type: Array, default: () => [] },
  needed: { type: Boolean, default: false },
})

const { t } = useI18n()
const open = ref(false)

const isInside = (place) => props.places.includes(place)
watch(
  () => props.needed || isInside(askedAnchor.value) || isInside(step.value?.control.split(":")[1]),
  (asked) => {
    if (!asked) return
    open.value = true
    if (isInside(askedAnchor.value)) askedAnchor.value = ""
  },
  { immediate: true },
)
</script>
