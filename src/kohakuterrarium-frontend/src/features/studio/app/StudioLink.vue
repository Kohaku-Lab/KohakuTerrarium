<template>
  <button v-if="place && hasStudio" type="button" class="shrink-0 flex items-center gap-1.5 text-warm-500 hover:text-iolite" :title="t('lab.studio.open', { name: place.name })" data-test="open-in-studio" @click="openCreatureInStudio(place)">
    <span class="i-carbon-tool-box" /><span v-if="!icon">{{ t("lab.studio.edit") }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { openCreatureInStudio } from "@/features/shell/rail/useOpenStudio"
import { creaturePlace } from "@/features/studio/app/creaturePlace"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/** From a creature that runs to its files in Studio. Phones have no Studio. */
const props = defineProps({
  /** One of a session's creatures. */
  creature: { type: Object, default: null },
  /** Without words, for a bar. */
  icon: { type: Boolean, default: false },
})

const { t } = useI18n()
const { hasStudio } = useShellKind()
const place = computed(() => creaturePlace(props.creature))
</script>
