<template>
  <button v-if="place && hasStudio" type="button" class="shrink-0 flex items-center gap-1.5 text-warm-500 hover:text-iolite" :title="t('lab.studio.open', { name: place.name })" data-test="open-in-studio" @click="open">
    <span class="i-carbon-tool-box" /><span v-if="!icon">{{ t("lab.studio.edit") }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { setAppMode } from "@/features/shell/rail/useAppMode"
import { creaturePlace } from "@/features/studio/app/creaturePlace"
import { goStudio } from "@/features/studio/app/useStudioRoute"
import { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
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
const { openWorkspace } = useStudioWorkspace()
const place = computed(() => creaturePlace(props.creature))

async function open() {
  const { workspace, name } = place.value
  try {
    await openWorkspace(workspace)
  } catch {
    return
  }
  goStudio({ view: "creature", name })
  setAppMode("studio")
}
</script>
